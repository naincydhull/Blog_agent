#!/usr/bin/env python3
"""
main.py - Entry point of the Blogger Agent.

Runs the daily pipeline:
  1. Find a fresh topic (topic_finder)
  2. Write the Hinglish blog with Groq (blog_writer)
  3. Add a Pixabay image at the top (image_fetcher)
  4. Save the HTML into output/
  5. Publish to Blogger unless --dry-run (blogger_publisher)

Flags:
  --dry-run  do NOT post to Blogger, only save HTML in output/
  --draft    publish as a Blogger draft (isDraft=true) instead of live
"""

import argparse
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

import blogger_publisher
import blog_writer
import config
import image_fetcher
import topic_finder

# Clear log format with timestamps, e.g. 2026-12-17 10:56:01 [INFO] ...
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("blogger_agent")


def save_output_html(title, html):
    """Save the finished HTML into output/ and return the file path."""
    config.OUTPUT_DIR.mkdir(exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60]
    stamp = datetime.now().strftime("%Y-%m-%d")
    path = config.OUTPUT_DIR / f"{stamp}-{slug}.html"
    path.write_text(html, encoding="utf-8")
    logger.info("HTML saved to %s", path)
    return path


def parse_args():
    parser = argparse.ArgumentParser(
        description="Blogger Agent - writes and publishes one blog post."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Do NOT post to Blogger, only save the HTML in output/",
    )
    parser.add_argument(
        "--draft",
        action="store_true",
        help="Publish as a Blogger draft (isDraft=true) instead of live",
    )
    return parser.parse_args()


def main():
    args = parse_args()

    try:
        # Groq is always needed (it writes the blog)
        config.require("GROQ_API_KEY")
        if not args.dry_run:
            # Publishing needs the blog id too
            config.require("BLOG_ID")

        # 1. Fresh topic (never repeats one from used_topics.json)
        topic = topic_finder.find_topic()

        # 2. Write the blog (trending titles are only inspiration)
        blog = blog_writer.write_blog(topic)
        title = blog["title"]
        html = blog["html"]
        logger.info("Title: %s", title)

        # 3. Try to add a Pixabay image at the top (optional)
        image = image_fetcher.fetch_image(blog["image_keyword"])
        html = image_fetcher.insert_image(html, image)

        # 4. Always keep a copy in output/
        output_path = save_output_html(title, html)

        # 5. Publish (unless dry run)
        if args.dry_run:
            logger.info("--dry-run: nothing posted to Blogger.")
            print(f"\nDRY RUN OK - HTML saved at: {output_path}")
        else:
            result = blogger_publisher.publish(
                title=title,
                html=html,
                labels=blog["labels"],
                draft=args.draft,
            )
            url = result.get("url", "(no url returned)")
            kind = "DRAFT" if args.draft else "LIVE"
            print(f"\n{kind} post created: {url}")
            logger.info("Post URL: %s", url)

        # 6. Only after a successful run, remember the topic
        topic_finder.mark_topic_used(topic)
        logger.info("Done. Have a nice day!")

    except FileNotFoundError as exc:
        logger.error("File missing: %s", exc)
        sys.exit(1)
    except RuntimeError as exc:
        logger.error("%s", exc)
        sys.exit(1)
    except KeyboardInterrupt:
        logger.warning("Cancelled by user.")
        sys.exit(130)
    except Exception as exc:  # catch-all so you always see a clear message
        logger.exception("Unexpected error: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
