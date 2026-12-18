# Blogger Agent

Automatically writes **one Hinglish blog post per day** and publishes it to your
Blogger blog.

- Finds a fresh topic from Google Trends / Google News (India, geo=IN)
- Writes the post with the Groq API (Hinglish tone, 700-1000 words)
- Adds a free Pixabay image at the top
- Publishes with the Blogger API (`--draft` for draft, `--dry-run` for no posting)

## Project structure

```
Blogger Agent/
├── main.py                 # entry point (--dry-run, --draft)
├── config.py               # loads .env + editable NICHE_KEYWORDS list
├── topic_finder.py         # trending topics (Google Trends/News RSS)
├── blog_writer.py          # Groq writes the Hinglish blog
├── image_fetcher.py        # Pixabay image for the post
├── blogger_publisher.py    # Blogger API v3 + OAuth login
├── used_topics.json        # history of used topics (auto-created)
├── output/                 # saved HTML of each post
├── requirements.txt
├── .env.example            # copy this to .env
├── .gitignore
└── .github/workflows/daily.yml   # ready for scheduled daily runs
```

## Setup (first time)

### 1. Install

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Fill .env

```bash
cp .env.example .env
```

Then edit `.env` and fill in:

| Key | Where to get it |
|-----|-----------------|
| `GROQ_API_KEY` | https://console.groq.com → API Keys |
| `GROQ_MODEL` | any Groq model name (default is fine) |
| `PIXABAY_API_KEY` | https://pixabay.com/api/docs/ (free) |
| `BLOG_ID` | number in your blog URL `.../posts/BLOG_ID/` (see below) |
| `NICHE` | your niche, e.g. `AI tools, technology news, student career tips` |
| `GOOGLE_API_KEY` / `GOOGLE_CX` | optional, for Google Custom Search |

**Find your BLOG_ID:** open your blog, click a post, the URL looks like
`https://YOURNAME.blogspot.com/posts/1234567890123456789` → that long number
is the BLOG_ID.

### 3. Blogger login (client_secret.json)

1. Go to https://console.cloud.google.com → create a project
2. **APIs & Services → Enable APIs** → enable **Blogger API v3**
3. **APIs & Services → Credentials → Create Credentials → OAuth client ID**
   - Application type: **Desktop app**
4. Download the JSON and save it in this folder as `client_secret.json`

The first run opens your browser → click **Allow** → login is saved to
`token.json` (auto-refreshed later). Both files are ignored by git.

## Commands

```bash
# test run - writes HTML into output/ only, does NOT post
python main.py --dry-run

# publish as a Blogger draft (check it in Blogger first)
python main.py --draft

# publish live - prints the final post URL
python main.py
```

Run any command again and it will pick a **new** topic (old ones are saved in
`used_topics.json`).

## Daily posts later (GitHub Actions)

The workflow skeleton is already at `.github/workflows/daily.yml`
(scheduled every day at 10:00 AM IST). To switch it on:

1. Push this folder to a GitHub repo
2. Repo → **Settings → Secrets and variables → Actions** and add:
   `GROQ_API_KEY`, `GROQ_MODEL`, `PIXABAY_API_KEY`, `BLOG_ID`, `NICHE`,
   `CLIENT_SECRET_JSON` (contents of client_secret.json),
   `TOKEN_JSON` (contents of token.json - create it by running locally once)
3. Enable the workflow in the **Actions** tab

## Good to know

- **Edit your niche keywords** in `config.py` → `NICHE_KEYWORDS`
- Logs print with timestamps, network errors retry automatically
- If Pixabay has no image, the post still publishes without one
- Generated HTML is always kept in `output/`
