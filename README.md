# Amazon India FMCG Intelligence Agent (₹0/Month Stack)

Automated daily 6:00 AM IST scraper for Amazon India (`amazon.in`) Bestseller lists (Top 100 per category — starting with **Breakfast Muesli & Oats**).

## Included Files
- `MASTER_PROMPT.md` — Modular system prompt covering schema, rules, and anti-hallucination guidelines.
- `schema.sql` — PostgreSQL schema for Supabase/Neon (`dim_categories`, `dim_products`, `fact_daily_snapshots`, `scrape_error_logs`).
- `amazon_fmcg_agent.py` — Playwright + Gemini API (`google-genai`) scraper with smart DB caching.
- `requirements.txt` — Python dependencies.
- `.env.example` — Environment variables template.
- `.github/workflows/daily_scrape.yml` — GitHub Actions workflow scheduled for 6:00 AM IST (`30 0 * * *` UTC).

## Quick Setup (Zero Cost)
1. **Supabase:** Create a free project at `supabase.com`, run `schema.sql` in the SQL Editor, and copy your PostgreSQL connection URI.
2. **Gemini API:** Get a free API key from Google AI Studio (`aistudio.google.com`).
3. **GitHub:** Push all files in this folder to a GitHub repository.
4. **Secrets:** Under **Settings → Secrets and variables → Actions**, add:
   - `DATABASE_URL`
   - `GEMINI_API_KEY`
5. **Run:** Trigger a manual test from the **Actions** tab, or wait for the automatic 6:00 AM IST run.
