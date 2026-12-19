"""
blogger_publisher.py - Publishes the post to Blogger (Blogger API v3).

OAuth 2.0 desktop app flow:
  1. First run: opens your browser, you click "Allow",
     and the login is saved in token.json.
  2. Later runs: token.json is loaded and refreshed automatically.

You need:
  - client_secret.json  (from Google Cloud Console, desktop app type)
  - BLOG_ID in .env
"""

import json
import logging

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

import config

logger = logging.getLogger(__name__)

# Full access to manage posts on your Blogger blog
SCOPES = ["https://www.googleapis.com/auth/blogger"]


def _save_token(creds):
    """Store the Google login in token.json for next time."""
    config.TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    logger.info("Token saved to %s", config.TOKEN_FILE.name)


def _get_credentials():
    """Load saved login, refresh it, or open the browser on first run."""

    # ---- Path 1 (preferred): login with the 3 Google keys from .env ----
    # GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET + GOOGLE_REFRESH_TOKEN
    # No client_secret.json needed when these are filled.
    if config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET and config.GOOGLE_REFRESH_TOKEN:
        creds = Credentials(
            token=None,                      # access token abhi nahi hai
            refresh_token=config.GOOGLE_REFRESH_TOKEN,
            client_id=config.GOOGLE_CLIENT_ID,
            client_secret=config.GOOGLE_CLIENT_SECRET,
            token_uri="https://oauth2.googleapis.com/token",
            scopes=SCOPES,
        )
        try:
            creds.refresh(Request())         # refresh token se naya access token
            logger.info("Google login OK (using .env GOOGLE_REFRESH_TOKEN)")
            _save_token(creds)
            return creds
        except Exception as exc:
            raise RuntimeError(
                "Google login failed with .env keys: "
                f"{exc}\nCheck GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET / "
                "GOOGLE_REFRESH_TOKEN in .env (refresh token expire ho "
                "sakta hai - naya banao)."
            ) from exc

    # ---- Path 2 (fallback): client_secret.json + browser login ----
    creds = None

    # 1. Try the saved token from a previous run
    if config.TOKEN_FILE.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(config.TOKEN_FILE), SCOPES)
        except (ValueError, json.JSONDecodeError) as exc:
            logger.warning("token.json is invalid (%s) - will ask for login again", exc)
            creds = None

    # 2. Refresh it if it expired
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save_token(creds)
            logger.info("Token refreshed automatically")
        except Exception as exc:  # refresh can fail if password/permission changed
            logger.error("Token refresh failed (%s) - delete token.json and run again", exc)
            raise RuntimeError(
                "Could not refresh Google login. Delete token.json and run main.py again."
            ) from exc

    # 3. No valid login yet -> open the browser (first run)
    if not creds or not creds.valid:
        if not config.CLIENT_SECRET_FILE.exists():
            raise FileNotFoundError(
                "client_secret.json not found in the project folder.\n"
                "Download it from Google Cloud Console (OAuth client, Desktop app) "
                "and save it here as client_secret.json"
            )
        logger.info("Opening browser for Google login (first run)...")
        flow = InstalledAppFlow.from_client_secrets_file(
            str(config.CLIENT_SECRET_FILE), SCOPES
        )
        creds = flow.run_local_server(port=0)  # opens your browser
        _save_token(creds)

    return creds


def publish(title, html, labels, draft=False, schedule_at=None):
    """Insert the post into Blogger. Returns the API response (has 'url').

    schedule_at (datetime, IST) -> post SCHEDULED hota hai us time par.
    draft=True  -> post draft ban jata hai.
    warna       -> post turant live.
    """
    if not config.BLOG_ID:
        raise RuntimeError("BLOG_ID is empty. Copy your blog id into .env")

    creds = _get_credentials()
    service = build("blogger", "v3", credentials=creds, cache_discovery=False)

    post = {
        "title": title,
        "content": html,
        "labels": labels,
    }

    # ---- Scheduled post: draft insert + publish with future date ----
    if schedule_at is not None:
        # 1. Draft ke roop me insert (taaki abhi live na ho)
        logger.info("Creating draft for scheduling...")
        draft_post = (
            service.posts()
            .insert(blogId=config.BLOG_ID, body=post, isDraft=True)
            .execute()
        )
        post_id = draft_post.get("id")
        # 2. publishDate ke saath publish -> Blogger us time par khud post karega
        publish_date = schedule_at.strftime(f"%Y-%m-%dT%H:%M:%S{config.IST_OFFSET}")
        logger.info("Scheduling post id=%s for %s", post_id, publish_date)
        result = (
            service.posts()
            .publish(blogId=config.BLOG_ID, postId=post_id, publishDate=publish_date)
            .execute()
        )
        logger.info("Post scheduled, status=%s", result.get("status"))
        return result

    # ---- Immediate publish (live ya draft) ----
    logger.info("Publishing to Blogger (draft=%s)...", draft)
    # isDraft=true saves it as a draft instead of going live
    result = service.posts().insert(
        blogId=config.BLOG_ID, body=post, isDraft=bool(draft)
    ).execute()

    logger.info("Blogger post created, id=%s", result.get("id"))
    return result
