#!/usr/bin/env python3
"""Fetch one App ID across several country stores and compare reception.

The same app is often received very differently by store/region — rating,
volume, and sentiment can diverge sharply for global apps. This fetches each
country into its own subfolder (reusing fetch_reviews.py so the parsing stays in
one place) and emits a side-by-side comparison as CSV and markdown.

For a single-country, local-only app this adds little; for a global app it
quickly shows where the app is loved and where it's in trouble.

Usage:
    python3 compare_countries.py --app-id 389801252 \
        --countries us,gb,de,tr,jp --pages 10 --out-dir ./app-store-reviews/389801252-compare

Outputs (in --out-dir):
    <country>/reviews.{csv,json}   — raw per country (via fetch_reviews.py)
    comparison.csv                 — one row per country
    comparison.md                  — readable table + notes
"""

import argparse
import csv
import json
import os
import sys

# Import the sibling fetcher and stats module so logic isn't duplicated.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch_reviews  # noqa: E402
import compute_stats  # noqa: E402

COLUMNS = [
    "country", "app_name", "total_reviews", "weighted_average",
    "pct_1_star", "pct_5_star", "pct_positive", "pct_negative", "pct_neutral",
    "date_oldest", "date_newest",
]


def analyze_country(app_id, country, pages, out_dir):
    """Fetch one country and return a comparison row (or None on failure)."""
    cdir = os.path.join(out_dir, country)
    try:
        app_name, reviews, _ = fetch_reviews.collect(country, app_id, pages)
    except Exception as exc:  # network/HTTP — record as a failed row, keep going
        sys.stderr.write(f"[warn] {country}: fetch failed: {exc}\n")
        return None
    reviews = fetch_reviews.dedupe(reviews)
    dates = [r["date"] for r in reviews if r["date"]]
    meta = {
        "app_id": app_id, "app_name": app_name, "country": country,
        "total_reviews": len(reviews),
        "date_oldest": min(dates) if dates else "",
        "date_newest": max(dates) if dates else "",
    }
    fetch_reviews.write_outputs(cdir, "reviews", meta, reviews)

    if not reviews:
        return {**{c: "" for c in COLUMNS}, "country": country, "app_name": app_name,
                "total_reviews": 0}

    stats = compute_stats.compute(reviews, recent_months=6)
    dist = stats["rating_distribution"]
    sent = stats["sentiment_baseline"]
    return {
        "country": country,
        "app_name": app_name,
        "total_reviews": stats["total_reviews"],
        "weighted_average": stats["weighted_average"],
        "pct_1_star": dist["1"]["pct"],
        "pct_5_star": dist["5"]["pct"],
        "pct_positive": sent["positive"]["pct"],
        "pct_negative": sent["negative"]["pct"],
        "pct_neutral": sent["neutral"]["pct"],
        "date_oldest": meta["date_oldest"][:10],
        "date_newest": meta["date_newest"][:10],
    }


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_md(rows, app_id, path):
    head = "| " + " | ".join(COLUMNS) + " |\n"
    sep = "|" + "|".join("---" for _ in COLUMNS) + "|\n"
    body = "".join(
        "| " + " | ".join(str(row.get(c, "")) for c in COLUMNS) + " |\n" for row in rows
    )
    note = (
        "\n> Sentiment percentages are the rating-only baseline "
        "(4-5 positive, 1-2 negative, 3 neutral). Note that each store's feed "
        "covers only its most recent reviews, so date ranges may differ.\n"
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f"# Cross-Country Comparison — App {app_id}\n\n{head}{sep}{body}{note}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compare an app across country stores.")
    parser.add_argument("--app-id", required=True, help="Numeric App Store App ID")
    parser.add_argument("--countries", required=True, help="Comma-separated ISO codes, e.g. us,gb,de,tr")
    parser.add_argument("--pages", type=int, default=10, help="Max pages per country (default: 10)")
    parser.add_argument("--out-dir", default=".", help="Output directory")
    args = parser.parse_args(argv)

    if not args.app_id.isdigit():
        sys.stderr.write(f"[error] --app-id must be numeric, got: {args.app_id}\n")
        return 3

    countries = [c.strip().lower() for c in args.countries.split(",") if c.strip()]
    os.makedirs(args.out_dir, exist_ok=True)

    rows = []
    for country in countries:
        sys.stderr.write(f"[info] fetching {country} ...\n")
        row = analyze_country(args.app_id, country, args.pages, args.out_dir)
        if row:
            rows.append(row)

    if not rows:
        sys.stderr.write("[error] no countries returned data.\n")
        return 2

    csv_path = os.path.join(args.out_dir, "comparison.csv")
    md_path = os.path.join(args.out_dir, "comparison.md")
    write_csv(rows, csv_path)
    write_md(rows, args.app_id, md_path)

    print(json.dumps({"countries": countries, "rows": rows,
                      "csv_path": csv_path, "md_path": md_path},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
