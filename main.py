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
from datetime import datetime, timedelta, timezone
from pathlib import Path

import blogger_publisher
import blog_writer
import config
import image_fetcher
import topic_finder

# India Standard Time (scheduling isi me hoti hai)
IST = timezone(timedelta(hours=5, minutes=30))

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
    parser.add_argument(
        "--schedule",
        metavar="TIME",
        help='Schedule the post: "HH:MM" (aaj, IST) ya "YYYY-MM-DD HH:MM"',
    )
    return parser.parse_args()


def parse_schedule(value):
    """'13:00' ya '2026-12-21 10:00' ko IST datetime me badalta hai."""
    now = datetime.now(IST)
    for fmt in ("%H:%M", "%Y-%m-%d %H:%M"):
        try:
            dt = datetime.strptime(value.strip(), fmt)
        except ValueError:
            continue
        if fmt == "%H:%M":
            # Sirf time diya hai -> aaj ki date laga do
            dt = dt.replace(year=now.year, month=now.month, day=now.day)
        dt = dt.replace(tzinfo=IST)
        if dt <= now:
            raise ValueError(
                f"Schedule time '{value}' future me hona chahiye "
                f"(abhi {now.strftime('%H:%M')} IST hai)"
            )
        return dt
    raise ValueError('Schedule format galat hai - "HH:MM" ya "YYYY-MM-DD HH:MM" use karo')


def read_post_count():
    """Kitne blogs abhi tak live/schedule huye (post_count.txt)."""
    try:
        return int(config.POST_COUNT_FILE.read_text().strip() or "0")
    except (OSError, ValueError):
        return 0


def save_post_count(count):
    config.POST_COUNT_FILE.write_text(str(count), encoding="utf-8")


def portfolio_html(include):
    """Portfolio link ka paragraph (har doosre blog me)."""
    if not include:
        return ""
    return (
        "\n<p>Mera portfolio: "
        f'<a href="{config.PORTFOLIO_URL}" target="_blank" rel="noopener">'
        "naincydhull-portfolio.vercel.app</a></p>"
    )


def main():
    args = parse_args()

    try:
        # Groq is always needed (it writes the blog)
        config.require("GROQ_API_KEY")
        schedule_at = None
        if args.schedule:
            schedule_at = parse_schedule(args.schedule)
            if args.draft:
                logger.warning("--draft ignored, schedule mode me post scheduled hoga")
        elif not args.dry_run:
            # Publishing needs the blog id too
            config.require("BLOG_ID")

        # Portfolio rule: 1st blog ME link, 2nd ME NAHI, 3rd ME, 4th ME NAHI...
        post_count = read_post_count()
        include_portfolio = post_count % 2 == 0
        logger.info(
            "Post #%d -> portfolio link %s",
            post_count + 1,
            "HAA (add hoga)" if include_portfolio else "NAHI (skip)",
        )

        # 1. Fresh topic (never repeats one from used_topics.json)
        topic = topic_finder.find_topic()

        # 2. Write the blog (trending titles are only inspiration)
        blog = blog_writer.write_blog(topic)
        title = blog["title"]
        html = blog["html"]
        logger.info("Title: %s", title)

        # 2b. Portfolio link (sirf har doosre blog me)
        html = html + portfolio_html(include_portfolio)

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
                schedule_at=schedule_at,
            )
            url = result.get("url", "(no url returned)")
            if schedule_at:
                when = schedule_at.strftime("%d %b %Y, %I:%M %p IST")
                print(f"\nSCHEDULED for {when}: {url}")
                logger.info("Scheduled for %s | URL: %s", when, url)
                save_post_count(post_count + 1)  # scheduled post counts
            elif args.draft:
                print(f"\nDRAFT saved: {url}")
                logger.info("Draft URL: %s", url)
            else:
                print(f"\nLIVE post created: {url}")
                logger.info("Post URL: %s", url)
                save_post_count(post_count + 1)  # live post counts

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
