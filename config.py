"""
config.py - Loads all settings from the .env file.

Everything secret (API keys, blog id) lives in .env, never in the code.
Copy .env.example to .env and fill in your own values.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Read variables from .env into the program
load_dotenv()

# ------------------------------------------------------------------
# Folder paths (always based on where this file lives)
# ------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
USED_TOPICS_FILE = BASE_DIR / "used_topics.json"   # history of used topics
OUTPUT_DIR = BASE_DIR / "output"                   # saved HTML posts
CLIENT_SECRET_FILE = BASE_DIR / "client_secret.json"  # Blogger OAuth file
TOKEN_FILE = BASE_DIR / "token.json"               # saved Google login

# ------------------------------------------------------------------
# API keys / main settings (read from .env)
# ------------------------------------------------------------------
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
PIXABAY_API_KEY = os.getenv("PIXABAY_API_KEY", "").strip()
BLOG_ID = os.getenv("BLOG_ID", "").strip()
NICHE = os.getenv(
    "NICHE", "AI tools, technology news, student career tips"
).strip()

# Optional Google Custom Search (leave blank if you don't have it)
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "").strip()
GOOGLE_CX = os.getenv("GOOGLE_CX", "").strip()

# Google OAuth login (from .env - no client_secret.json needed if these 3 are set)
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
GOOGLE_REFRESH_TOKEN = os.getenv("GOOGLE_REFRESH_TOKEN", "").strip()

# ------------------------------------------------------------------
# Trending topic sources (no API key needed)
# ------------------------------------------------------------------
# "IN" = India. Change the geo code to follow another country.
GEO_COUNTRY = "IN"
GOOGLE_TRENDS_RSS = f"https://trends.google.com/trending/rss?geo={GEO_COUNTRY}"
GOOGLE_NEWS_RSS_INDIA_EN = "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en"
GOOGLE_NEWS_RSS_INDIA_HI = "https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi"

# Fallback searches when nothing trending matches our niche.
# Max 2 searches are done per run (see MAX_RSS_SEARCHES).
FALLBACK_SEARCH_QUERIES = ["AI tools", "digital marketing", "education students"]
MAX_RSS_SEARCHES = 2

# ------------------------------------------------------------------
# EDIT ME: keywords used to filter trending titles for our niche
# A trending title is kept only if it contains one of these words
# (case-insensitive, whole word). Add or remove words any time.
# NICHE: AI, digital marketing, social media, education
# ------------------------------------------------------------------
NICHE_KEYWORDS = [
    # --- AI + AI tools ---
    "ai", "artificial intelligence", "chatgpt", "chat gpt", "gemini",
    "copilot", "openai", "claude", "deepseek", "llm", "machine learning",
    "generative ai", "ai tool", "ai tools", "chatbot", "prompt",
    # --- Digital marketing ---
    "digital marketing", "marketing", "seo", "sem", "content marketing",
    "email marketing", "affiliate marketing", "branding", "advertising",
    "ads", "google ads", "facebook ads", "instagram ads", "campaign",
    "analytics", "copywriting", "funnel", "conversion",
    # --- Social media ---
    "social media", "instagram", "facebook", "youtube", "linkedin",
    "whatsapp", "reels", "shorts", "influencer", "viral", "meme",
    "followers", "creator", "content creator", "engagement", "algorithm",
    # --- Education / career ---
    "education", "student", "students", "college", "school", "university",
    "exam", "exams", "course", "courses", "learning", "scholarship",
    "career", "internship", "internships", "job", "jobs", "resume",
    "interview", "placement", "skill", "skills", "upskill", "free course",
]

# If the same topic appears again we skip it when similarity is above this
# (0.0 = never match, 1.0 = only exact matches count as same).
TOPIC_SIMILARITY_LIMIT = 0.75

# Portfolio link - har doosre blog me add hota hai (1st YES, 2nd NO, ...)
PORTFOLIO_URL = "https://naincydhull-portfolio.vercel.app/"

# Counter file - batata hai ki abhi tak kitne blogs live/schedule huye hain
POST_COUNT_FILE = BASE_DIR / "post_count.txt"

# Timezone for scheduling (IST = India Standard Time, UTC+5:30)
IST_OFFSET = "+05:30"


def require(*names):
    """Fail early with a clear message if a needed setting is missing."""
    missing = [n for n in names if not globals().get(n, "")]
    if missing:
        raise RuntimeError(
            "Missing required settings in .env: "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill them in."
        )
