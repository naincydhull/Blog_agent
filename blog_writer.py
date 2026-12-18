"""
blog_writer.py - Uses the Groq API to write a full Hinglish blog post.

Flow:
  1. Build a prompt with the topic (+ trending titles as inspiration only).
  2. Ask Groq for structured JSON (title, intro, sections, faq, ...).
  3. Parse the JSON safely with retries (Groq sometimes wraps it in ```).
  4. Convert the JSON into clean HTML (only p, h2, ul, li, strong tags).

The blog is written in Hinglish (Hindi in English script + English words),
friendly and conversational, 700-1000 words, no Devanagari, no fake facts.
"""

import json
import logging
import re

import requests

import config

logger = logging.getLogger(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# Word count limits (slightly loose so one small overshoot doesn't fail)
MIN_WORDS = 700
MAX_WORDS = 1000


# ----------------------------------------------------------------------
# Small helper: one Groq chat call with retries on network/limit errors
# ----------------------------------------------------------------------
def call_groq(prompt, temperature=0.7, max_tokens=4096, retries=3):
    """Send one prompt to Groq and return the reply text."""
    if not config.GROQ_API_KEY:
        raise RuntimeError("GROQ_API_KEY is empty. Fill it in .env first.")

    headers = {
        "Authorization": f"Bearer {config.GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config.GROQ_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    last_error = None
    for attempt in range(1, retries + 1):
        try:
            logger.info("Groq call %d/%d (model=%s)", attempt, retries, config.GROQ_MODEL)
            resp = requests.post(GROQ_URL, json=payload, headers=headers, timeout=90)

            if resp.status_code == 429:
                # Rate limit - wait and try again
                wait = 5 * attempt
                logger.warning("Groq rate limit, waiting %ss...", wait)
                import time
                time.sleep(wait)
                last_error = "rate limited"
                continue

            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

        except requests.RequestException as exc:
            last_error = exc
            logger.warning("Groq network error on attempt %d: %s", attempt, exc)
            import time
            time.sleep(3 * attempt)

    raise RuntimeError(f"Groq call failed after {retries} tries: {last_error}")


# ----------------------------------------------------------------------
# JSON handling - Groq sometimes adds ```json fences or extra text
# ----------------------------------------------------------------------
def _extract_json(text):
    """Pull the first JSON object out of the model reply."""
    # Remove ```json ... ``` fences if present
    text = re.sub(r"```(?:json)?", "", text).replace("```", "")
    # First { to last }
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON object found in model reply")
    return json.loads(text[start : end + 1])


def _validate(blog):
    """Check the JSON has everything we need. Raises ValueError if not."""
    for key in ("title", "intro", "sections", "conclusion", "labels", "image_keyword"):
        if not blog.get(key):
            raise ValueError(f"JSON is missing field: {key}")
    if not isinstance(blog["sections"], list) or not (4 <= len(blog["sections"]) <= 6):
        raise ValueError("sections must be a list of 4-6 items")
    if not isinstance(blog["labels"], list) or not (3 <= len(blog["labels"]) <= 5):
        raise ValueError("labels must be a list of 3-5 items")
    for section in blog["sections"]:
        if not section.get("heading") or not section.get("paragraphs"):
            raise ValueError("each section needs a heading and paragraphs")
    # FAQ is optional but must be a list if present
    if "faq" in blog and blog["faq"] is not None and not isinstance(blog["faq"], list):
        raise ValueError("faq must be a list")
    return blog


def _count_words(blog):
    """Rough word count of all the text in the post."""
    parts = [blog.get("title", ""), blog.get("intro", ""), blog.get("conclusion", "")]
    for s in blog.get("sections", []):
        parts.append(s.get("heading", ""))
        parts.extend(s.get("paragraphs", []))
        parts.extend(s.get("bullets", []))
    for q in blog.get("faq") or []:
        parts.append(q.get("question", ""))
        parts.append(q.get("answer", ""))
    return len(" ".join(parts).split())


# ----------------------------------------------------------------------
# The prompt - all blog rules live here
# ----------------------------------------------------------------------
def _build_prompt(topic, trending_titles, extra_note=""):
    trending_block = ""
    if trending_titles:
        lines = "\n".join(f"- {t}" for t in trending_titles[:6])
        trending_block = (
            "Today's trending headlines (use ONLY as inspiration for the angle, "
            "never copy their text):\n" + lines + "\n\n"
        )

    return f"""You are a friendly Indian blogger who writes for young students and tech lovers.

Write ONE original blog post on this topic: "{topic}"

{trending_block}RULES:
- Language: HINGLISH. Hindi words written in Roman/English script mixed with English words,
  the way young Indians chat on social media. Example tone:
  "Aaj ke time mein AI tools ne students ki life kaafi easy bana di hai."
  Do NOT use Devanagari (Hindi) script at all. Keep it friendly, simple, conversational.
- Do NOT copy any article text. Original content only.
- Do NOT invent facts, numbers or statistics. If unsure about a detail, keep it general.
- Length: 700-1000 words in total.
- Structure: catchy Hinglish title, short intro, 4-6 H2 sections with practical tips
  or examples, a short FAQ (2-3 questions), conclusion with a call to action (CTA).
- No markdown anywhere. No ##, no **, no bullet symbols like * or -.
- Labels: 3-5 short topic tags for Blogger (English or Hinglish, e.g. "AI Tools", "Student Career").
- image_keyword: ONE short English keyword for searching a stock photo
  (e.g. "laptop student", "artificial intelligence").

{extra_note}
Return ONLY valid JSON with this exact shape, no other text:
{{
  "title": "catchy Hinglish title",
  "intro": "1-2 short paragraphs as one string",
  "sections": [
    {{
      "heading": "H2 heading",
      "paragraphs": ["paragraph 1", "paragraph 2"],
      "bullets": ["optional bullet point", "another point"]
    }}
  ],
  "faq": [
    {{"question": "Q1?", "answer": "Short answer."}},
    {{"question": "Q2?", "answer": "Short answer."}}
  ],
  "conclusion": "short conclusion with a call to action",
  "labels": ["Label1", "Label2", "Label3"],
  "image_keyword": "english photo keyword"
}}"""


# ----------------------------------------------------------------------
# HTML building - only clean tags: p, h2, ul, li, strong
# ----------------------------------------------------------------------
def _clean(text):
    """Strip leftover markdown symbols and collapse blank space."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)   # [link](url) -> link
    text = text.replace("**", "").replace("__", "").replace("`", "")
    text = re.sub(r"^#+\s*", "", text, flags=re.MULTILINE)  # ## heading
    text = re.sub(r"\s+", " ", text).strip()
    return text


def build_html(blog):
    """Turn the JSON blog into a clean HTML body for Blogger."""
    parts = []

    parts.append(f"<p>{_clean(blog['intro'])}</p>")

    for section in blog["sections"]:
        parts.append(f"<h2>{_clean(section['heading'])}</h2>")
        for para in section.get("paragraphs", []):
            parts.append(f"<p>{_clean(para)}</p>")
        bullets = section.get("bullets") or []
        if bullets:
            items = "".join(f"<li>{_clean(b)}</li>" for b in bullets)
            parts.append(f"<ul>{items}</ul>")

    faq = blog.get("faq") or []
    if faq:
        parts.append("<h2>FAQ</h2>")
        for item in faq:
            parts.append(f"<p><strong>Q: {_clean(item['question'])}</strong></p>")
            parts.append(f"<p>A: {_clean(item['answer'])}</p>")

    parts.append("<h2>Conclusion</h2>")
    parts.append(f"<p>{_clean(blog['conclusion'])}</p>")

    return "\n".join(parts)


# ----------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------
def write_blog(topic, trending_titles=None):
    """Write the blog and return a dict with title, html, labels, keyword.

    Retries the whole generation if the JSON is broken or the word count
    is too far from 700-1000 words.
    """
    extra_note = ""
    last_error = None

    for attempt in range(1, 4):  # max 3 tries
        prompt = _build_prompt(topic, trending_titles, extra_note)
        raw = call_groq(prompt, temperature=0.7 + 0.1 * attempt)

        try:
            blog = _validate(_extract_json(raw))
        except (ValueError, json.JSONDecodeError) as exc:
            last_error = f"bad JSON: {exc}"
            logger.warning("Attempt %d gave bad JSON (%s), retrying...", attempt, exc)
            extra_note = "IMPORTANT: return ONLY the JSON object, nothing else."
            continue

        words = _count_words(blog)
        logger.info("Blog generated: %d words, %d sections, labels=%s",
                    words, len(blog["sections"]), blog["labels"])

        # Accept a slightly wide range so we don't loop forever
        if words < MIN_WORDS - 50 or words > MAX_WORDS + 100:
            last_error = f"word count {words} outside {MIN_WORDS}-{MAX_WORDS}"
            logger.warning("Attempt %d had %s, retrying...", attempt, last_error)
            extra_note = (
                f"Your last answer was {words} words. Write exactly "
                f"{MIN_WORDS}-{MAX_WORDS} words this time."
            )
            continue

        return {
            "title": _clean(blog["title"]),
            "html": build_html(blog),
            "labels": [str(l).strip() for l in blog["labels"] if str(l).strip()],
            "image_keyword": _clean(blog["image_keyword"]),
            "word_count": words,
        }

    raise RuntimeError(f"Could not generate a valid blog after 3 tries. Last problem: {last_error}")


def suggest_topic(niche):
    """Fallback: ask Groq for one fresh topic idea in the niche."""
    reply = call_groq(
        "Suggest ONE fresh, original blog topic for this niche: "
        f'"{niche}". '
        "It should suit young Indians (students and early-career people). "
        "Return only the topic as a short title, nothing else.",
        temperature=0.9,
        max_tokens=100,
        retries=2,
    )
    # First line only, strip quotes
    topic = reply.strip().splitlines()[0].strip().strip('"')
    return topic
