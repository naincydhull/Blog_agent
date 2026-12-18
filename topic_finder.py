"""
topic_finder.py - Picks today's blog topic for our niche.

Order of attempts (stops at the first success):
  1. Google Trends daily trending RSS (India, geo=IN) + Google News RSS
     (India, English and Hindi) -> keep titles that match NICHE_KEYWORDS
     from config.py -> pick the freshest one.
  2. Google News RSS search for our fallback niche keywords
     (max MAX_RSS_SEARCHES searches per run) -> freshest headline.
  3. Google Custom Search API - only if GOOGLE_API_KEY and GOOGLE_CX
     are set in .env (optional).
  4. Ask Groq to suggest one fresh topic idea in the niche.

A topic already in used_topics.json is never returned again, and a topic
is saved into used_topics.json only after a successful run (main.py).
"""

import difflib
import json
import logging
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import feedparser
import requests

import blog_writer
import config

logger = logging.getLogger(__name__)

USER_AGENT = "BloggerAgent/1.0 (personal blog bot)"


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------
def _fetch_feed(url, retries=3):
    """Download an RSS feed with retries and parse it with feedparser."""
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
            resp.raise_for_status()
            feed = feedparser.parse(resp.content)
            if feed.bozo and not feed.entries:
                raise ValueError(f"Feed could not be parsed: {feed.bozo_exception}")
            return feed.entries
        except (requests.RequestException, ValueError) as exc:
            last_error = exc
            logger.warning("Feed fetch failed (%s) attempt %d/%d: %s", url, attempt, retries, exc)
            time.sleep(2 * attempt)
    logger.error("Giving up on feed %s: %s", url, last_error)
    return []


def _matches_niche(title):
    """True if the title contains any NICHE_KEYWORDS entry (whole word)."""
    title_lower = title.lower()
    for word in config.NICHE_KEYWORDS:
        # \b = word boundary so "ai" matches "AI tools" but not "maintain"
        if re.search(r"\b" + re.escape(word.lower()) + r"\b", title_lower):
            return True
    return False


def _entry_date(entry):
    """Best-effort publish date of a feed entry (timezone-aware)."""
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            try:
                return datetime(*parsed[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError):
                pass
    for key in ("published", "updated"):
        raw = entry.get(key)
        if raw:
            try:
                return parsedate_to_datetime(raw)
            except (TypeError, ValueError):
                pass
    return None


def _normalize(text):
    """Lowercase and remove punctuation so two topics can be compared."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def load_used_topics():
    """Read used_topics.json (create it if missing)."""
    if not config.USED_TOPICS_FILE.exists():
        config.USED_TOPICS_FILE.write_text("[]", encoding="utf-8")
        return []
    try:
        data = json.loads(config.USED_TOPICS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Could not read used_topics.json (%s), starting fresh", exc)
        return []


def mark_topic_used(topic):
    """Append the topic to used_topics.json so it is never used again."""
    used = load_used_topics()
    if topic not in used:
        used.append(topic)
        config.USED_TOPICS_FILE.write_text(
            json.dumps(used, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info("Topic saved to used_topics.json: %s", topic)


def _is_used(topic):
    """Check the topic (or something very similar) was already used."""
    new = _normalize(topic)
    if not new:
        return True
    for old in load_used_topics():
        old_n = _normalize(old)
        if not old_n:
            continue
        if new == old_n or new in old_n or old_n in new:
            return True
        ratio = difflib.SequenceMatcher(None, new, old_n).ratio()
        if ratio >= config.TOPIC_SIMILARITY_LIMIT:
            return True
    return False


def _pick_freshest(candidates):
    """From a list of titles, return the freshest one that is not used yet."""
    # Sort by date (missing dates go last), newest first
    candidates = sorted(candidates, key=lambda c: c[1] or datetime.min.replace(tzinfo=timezone.utc),
                        reverse=True)
    for title, _date in candidates:
        if _is_used(title):
            logger.info("Skipping already-used topic: %s", title)
            continue
        return title
    return None


# ----------------------------------------------------------------------
# Attempt 1: Google Trends + Google News (India) filtered by niche
# ----------------------------------------------------------------------
def _trending_candidates():
    """Collect titles from Google Trends daily RSS and Google News India RSS."""
    sources = [
        ("Google Trends (IN)", config.GOOGLE_TRENDS_RSS),
        ("Google News India (EN)", config.GOOGLE_NEWS_RSS_INDIA_EN),
        ("Google News India (HI)", config.GOOGLE_NEWS_RSS_INDIA_HI),
    ]
    matched = []
    for name, url in sources:
        entries = _fetch_feed(url)
        logger.info("%s: %d items", name, len(entries))
        for entry in entries:
            title = (entry.get("title") or "").strip()
            if title and _matches_niche(title):
                matched.append((title, _entry_date(entry)))
    return matched


# ----------------------------------------------------------------------
# Attempt 2: Google News RSS search for niche keywords (max 2 per run)
# ----------------------------------------------------------------------
def _news_search_candidates():
    """Search Google News RSS for up to MAX_RSS_SEARCHES niche queries."""
    candidates = []
    queries = config.FALLBACK_SEARCH_QUERIES[: config.MAX_RSS_SEARCHES]
    for query in queries:
        url = (
            "https://news.google.com/rss/search?q="
            + requests.utils.quote(query)
            + "&hl=en-IN&gl=IN&ceid=IN:en"
        )
        logger.info("Google News RSS search: %s", query)
        entries = _fetch_feed(url)
        for entry in entries:
            title = (entry.get("title") or "").strip()
            if title:
                candidates.append((title, _entry_date(entry)))
        time.sleep(1)  # be gentle with Google
    return candidates


# ----------------------------------------------------------------------
# Attempt 3 (optional): Google Custom Search API
# ----------------------------------------------------------------------
def _custom_search_candidates():
    """Use Google Custom Search only if both keys exist in .env."""
    if not (config.GOOGLE_API_KEY and config.GOOGLE_CX):
        return []
    query = config.FALLBACK_SEARCH_QUERIES[0]
    url = "https://www.googleapis.com/customsearch/v1"
    params = {
        "key": config.GOOGLE_API_KEY,
        "cx": config.GOOGLE_CX,
        "q": query,
        "sort": "date",
        "num": 5,
    }
    try:
        resp = requests.get(url, params=params, timeout=30)
        resp.raise_for_status()
        items = resp.json().get("items", [])
        logger.info("Google Custom Search: %d results", len(items))
        return [(i.get("title", ""), None) for i in items if i.get("title")]
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Google Custom Search failed: %s", exc)
        return []


# ----------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------
def find_topic():
    """Return today's topic string. Raises if nothing could be found."""
    logger.info("Looking for a topic in niche: %s", config.NICHE)

    # 1. Today's trending topics (India) filtered by our keyword list
    matched = _trending_candidates()
    logger.info("Trending titles matching niche keywords: %d", len(matched))
    topic = _pick_freshest(matched)
    if topic:
        logger.info("Topic chosen from trending feed: %s", topic)
        return topic

    # 2. Google News RSS search (max 2 searches)
    search_hits = _news_search_candidates()
    topic = _pick_freshest(search_hits)
    if topic:
        logger.info("Topic chosen from news search: %s", topic)
        return topic

    # 3. Optional Google Custom Search API
    custom = _custom_search_candidates()
    topic = _pick_freshest(custom)
    if topic:
        logger.info("Topic chosen from Google Custom Search: %s", topic)
        return topic

    # 4. Last resort: let Groq invent one fresh idea
    logger.info("No match found - asking Groq for a topic idea...")
    topic = blog_writer.suggest_topic(config.NICHE)
    if topic and not _is_used(topic):
        logger.info("Topic chosen by Groq: %s", topic)
        return topic

    raise RuntimeError(
        "Could not find any fresh topic (trending, search and Groq all failed)."
    )
