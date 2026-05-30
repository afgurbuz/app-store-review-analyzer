# App Store Review Analyzer

An [Agent Skill](https://code.claude.com/docs/en/skills) that fetches Apple App
Store customer reviews for any App ID and produces a structured, six-dimension
analysis — entirely from the command line, no dashboard, no API keys.

Give it an App ID and it will:

1. **Fetch** up to ~500 of the most recent reviews via Apple's public RSS feed
   and save them as `reviews.csv` + `reviews.json`.
2. **Compute** the deterministic metrics (rating distribution, weighted average,
   monthly trend, and a per-version breakdown that flags which release dropped
   the rating) into `stats.json`.
3. **Analyze** six dimensions and write `analysis.json` + a `report.md` in
   Turkish or English.

## Install

Via the [skills.sh](https://www.skills.sh) CLI:

```bash
npx skills add afgurbuz/app-store-review-analyzer
```

Or clone into your skills directory manually:

```bash
git clone https://github.com/afgurbuz/app-store-review-analyzer \
  ~/.claude/skills/app-store-review-analyzer
```

Then just ask your agent something like *"analyze App Store reviews for app
389801252 in Turkish"* and the skill triggers automatically.

## The six dimensions

1. **Sentiment** — Positive / Negative / Neutral counts, %, and examples.
2. **Themes** — UI/UX, Performance, Features, Pricing, Customer Support, Bugs,
   Onboarding, Other — with counts and top verbatim quotes.
3. **Rating distribution, trend & versions** — per-star breakdown, weighted
   average, monthly trend, and version-over-version regressions.
4. **Competitor mentions** — named comparisons with the surrounding sentence.
5. **Feature requests** — top requests, semantically grouped by frequency.
6. **Critical issues** — crashes, data loss, payment failures, rating drops,
   tagged HIGH / MEDIUM with example quotes.

## Optional modes

- **Enriched spreadsheet** — `enrich_csv.py` adds `sentiment` and `themes`
  columns so you can filter reviews in Excel / Sheets.
- **Cross-country comparison** — `compare_countries.py` fetches one app across
  several country stores and writes a side-by-side `comparison.csv` / `.md`.
- **Gemini analysis** — `analyze_with_gemini.py` runs the analysis through the
  `gemini` CLI instead of the host agent (requires `gemini` installed and
  authenticated).

## Using the scripts directly

The scripts are plain Python 3 (standard library only — no `pip install`):

```bash
# 1. Fetch
python3 scripts/fetch_reviews.py --app-id 389801252 --country us --pages 10 \
    --out-dir ./app-store-reviews/389801252-us --prefix reviews

# 2. Deterministic stats (incl. version regressions)
python3 scripts/compute_stats.py --in ./app-store-reviews/389801252-us/reviews.json \
    --out ./app-store-reviews/389801252-us/stats.json

# Optional: enriched, filterable CSV
python3 scripts/enrich_csv.py --in ./app-store-reviews/389801252-us/reviews.json \
    --out ./app-store-reviews/389801252-us/reviews_enriched.csv

# Optional: compare across stores
python3 scripts/compare_countries.py --app-id 389801252 --countries us,gb,de,tr,jp \
    --pages 10 --out-dir ./app-store-reviews/389801252-compare
```

## How to find an App ID

It's the number in the App Store URL:
`https://apps.apple.com/app/instagram/id389801252` → `389801252`.

## Requirements

- Python 3.8+ (standard library only).
- For the optional Gemini mode: the [`gemini` CLI](https://github.com/google-gemini/gemini-cli),
  installed and authenticated.

## Notes & limitations

- Apple's RSS feed returns at most ~500 recent reviews (50 per page × 10 pages).
  For a high-volume app these may all fall within a few days, so a multi-month
  trend won't be available — the report says so plainly rather than implying one.
- The skill never fabricates reviews. Every quote in a report is verbatim from a
  fetched review; if the feed errors, it reports the error.

## License

[MIT](./LICENSE)
