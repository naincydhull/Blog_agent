"""
image_fetcher.py - Grabs a landscape photo from Pixabay for the post.

- Uses the free Pixabay API (key from .env: PIXABAY_API_KEY).
- No API key? No problem - the post simply continues without an image.
- The image is placed at the TOP of the post with alt text and the
  credit line "Image from Pixabay".
"""

import logging
import random
import time

import requests

import config

logger = logging.getLogger(__name__)

PIXABAY_URL = "https://pixabay.com/api/"


def fetch_image(keyword, retries=3):
    """Search Pixabay for a landscape photo. Returns a dict or None."""
    if not config.PIXABAY_API_KEY:
        logger.warning("PIXABAY_API_KEY is empty - continuing without an image.")
        return None

    params = {
        "key": config.PIXABAY_API_KEY,
        "q": keyword,
        "image_type": "photo",        # photos only, no clipart
        "orientation": "horizontal",  # landscape, good for blog headers
        "per_page": 10,
        "safesearch": "true",
    }

    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(PIXABAY_URL, params=params, timeout=30)
            resp.raise_for_status()
            hits = resp.json().get("hits", [])
            if not hits:
                logger.info("No Pixabay image for keyword '%s'", keyword)
                return None

            pick = random.choice(hits)
            image = {
                "url": pick.get("largeImageURL") or pick.get("webformatURL"),
                "page_url": pick.get("pageURL", ""),
                "user": pick.get("user", ""),
                "alt": keyword,
            }
            logger.info("Pixabay image found for '%s' by %s", keyword, image["user"])
            return image

        except (requests.RequestException, ValueError) as exc:
            logger.warning("Pixabay attempt %d/%d failed: %s", attempt, retries, exc)
            time.sleep(2 * attempt)

    logger.error("Pixabay failed after %d tries - continuing without image.", retries)
    return None


def insert_image(html, image):
    """Put the image block at the top of the HTML body."""
    if not image or not image.get("url"):
        return html

    block = (
        '<figure style="margin:0 0 16px;">'
        f'<img src="{image["url"]}" alt="{image["alt"]}" '
        'style="width:100%;height:auto;display:block;border-radius:8px;" />'
        '<figcaption style="font-size:12px;color:#777;margin-top:6px;">'
        "Image from Pixabay"
        "</figcaption>"
        "</figure>"
    )
    return block + "\n" + html
