---
name: app-store-review-analyzer
description: Fetches and analyzes Apple App Store customer reviews for a given App ID, producing a six-dimension analysis (sentiment, themes, rating + version trend, competitor mentions, feature requests, critical issues) plus raw-review CSV/JSON and a markdown report. Use this whenever the user wants to understand, summarize, or audit App Store reviews — e.g. "analyze reviews for app 389801252", "App Store yorumlarını incele", "what are users complaining about in this app", "pull the latest reviews and tell me the top feature requests", "which app version tanked the rating", "compare this app's reviews across countries", or gives a numeric App Store App ID and asks anything about its reception. CLI-based, no dashboard. Outputs in Turkish or English.
---

# App Store Review Analyzer

Fetch Apple App Store reviews via the public RSS feed, then analyze them across
six dimensions and deliver a structured report. This is a CLI workflow: Python
scripts do the network fetch and the deterministic number-crunching; you (the
agent) do the semantic analysis by reading that data. There is no dashboard and
no server.

## Inputs

Collect these from the user (ask only for what's missing):

- **App ID** (required) — the numeric App Store ID, e.g. `389801252`.
- **Output language** — Turkish (TR) or English (EN). Default to EN if unstated.
- **Country code** (optional) — ISO 2-letter for the feed, default `us`. The
  country only changes *which* store's reviews are pulled, not the report language.

If the user gives a name instead of an ID ("analyze Instagram reviews"), ask for
the numeric App ID, or offer to look it up — don't guess one.

## Where outputs go — this matters for the user

Always write into the user's **current working directory**, never `/tmp` or a
scratch path they can't easily find. Use one predictable folder per run so all
artifacts sit together:

```
./app-store-reviews/<app_id>-<country>/
    reviews.csv        reviews.json        (raw, from fetch_reviews.py)
    stats.json                             (deterministic metrics, from compute_stats.py)
    reviews_enriched.csv                   (optional, from enrich_csv.py)
    analysis.json      report.md           (your six-dimension analysis)
```

After the run, tell the user the folder path and list the files so they can open
them directly.

## Workflow

### Step 1 — Fetch raw reviews (always via the script)

```bash
python3 scripts/fetch_reviews.py --app-id <ID> [--country us] [--pages 10] \
    --out-dir ./app-store-reviews/<ID>-<country> --prefix reviews
```

It walks up to N pages of the RSS feed, parses the Atom XML, dedupes, resolves
the app name from the iTunes Lookup API, writes `reviews.csv` + `reviews.json`,
and prints a JSON summary (app name, total, date range, paths) to stdout. Always
run all 10 pages unless asked otherwise — Apple caps the feed at ~500 reviews
(50/page × 10), and stopping early under-samples.

Don't hand-roll the fetch with WebFetch or curl. The script handles feed quirks
that are easy to get wrong:

- **Don't skip the first entry.** Some feeds prepend an app-metadata entry; many
  start straight at the first real review. The script keys on the presence of an
  `im:rating` element rather than position, so it never drops a real review.
- The reviews feed's root title is generic ("iTunes Store: Customer Reviews"),
  so the app name comes from a separate Lookup API call — handled for you.

If the script exits non-zero (network/HTTP error, bad App ID), report the error
plainly. Never fabricate reviews to fill a gap.

### Step 2 — Compute deterministic stats (via the script)

```bash
python3 scripts/compute_stats.py --in <folder>/reviews.json --out <folder>/stats.json
```

This produces the exact numeric backbone so you don't tally by hand: rating
distribution + %, weighted average, monthly trend (+ month-over-month drops),
**per-version breakdown with regression flags** (which release dropped the
rating), and a rating-only sentiment baseline. Read `stats.json` and use these
numbers verbatim in the report — your job is interpretation, not arithmetic.

### Step 3 — Read the reviews and analyze the semantic dimensions

Read `reviews.json`. Each review has: `review_id`, `author`, `rating` (1–5),
`title`, `body`, `app_version`, `date` (ISO 8601). Reviews may be in any
language — analyze them regardless, but write the report in the user's chosen
output language only.

`stats.json` already covers dimension 3 (ratings/trend/versions) and a sentiment
floor. Your judgment carries the rest: sentiment nuance (override the rating
baseline when text disagrees), theme assignment, competitor mentions, grouping
feature requests, and critical-issue triage. The full definition of all six
dimensions, the analysis-JSON schema, and the report template are in
`references/analysis-spec.md` — **read it now.**

### Step 4 — Write the outputs

In the same run folder:

- **Raw reviews** — already written by Step 1 (CSV + JSON).
- **stats.json** — already written by Step 2.
- **analysis.json** — the structured six-dimension results (schema in the spec).
- **report.md** — the full report using the exact template in the spec, in the
  user's language. Also show the report (or a tight summary) in the conversation.

## Optional modes

Reach for these when the request calls for them.

### Enriched spreadsheet (sentiment + theme columns)

When the user wants to slice reviews in Excel / Sheets:

```bash
python3 scripts/enrich_csv.py --in <folder>/reviews.json --out <folder>/reviews_enriched.csv
```

Adds `sentiment` (from rating) and `themes` (multilingual keyword match) columns.
This is a fast heuristic for filtering — note that to the user. If they need
labels that reflect the text rather than the stars, refine specific rows yourself.

### Cross-country comparison

When the user asks how an app is received in different stores (most useful for
global apps):

```bash
python3 scripts/compare_countries.py --app-id <ID> --countries us,gb,de,tr,jp \
    --pages 10 --out-dir ./app-store-reviews/<ID>-compare
```

Fetches each country into its own subfolder and writes `comparison.csv` +
`comparison.md` (per-country average, distribution, sentiment baseline, volume).

### Run the analysis through Gemini instead of yourself

The user may want the analysis produced by Gemini (requires the `gemini` CLI on
PATH and authenticated). After Steps 1–2:

```bash
python3 scripts/analyze_with_gemini.py --in <folder>/reviews.json \
    --stats <folder>/stats.json --language TR --out <folder>/report.md
```

It assembles the spec + stats + reviews into one prompt, pipes it to Gemini over
stdin, and saves the returned markdown report. Everything else (folders, raw
data, naming) stays identical, so this is a drop-in alternative for Step 3–4's
report. If `gemini` isn't installed/authenticated, fall back to analyzing it
yourself.

## Rules

- **No hallucination.** Never invent reviews or numbers. Every quote in the
  report must come verbatim from a fetched review. If the feed errors, say so.
- **Small samples.** If fewer than 10 reviews are found, note the limitation and
  proceed with what's available rather than padding.
- **Rounding.** Percentages to 1 decimal place; weighted average to 2 decimals
  (compute_stats.py already does this).
- **Tone.** Factual and analytical throughout. Editorialize only in the closing
  Executive Summary.
- **Language.** Detect review language as needed for analysis, but the entire
  report — headings, labels, summary — is in the user's chosen output language;
  keep quotes verbatim in their original language.
