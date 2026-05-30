#!/usr/bin/env python3
"""Fetch Apple App Store customer reviews via the public RSS feed.

Iterates pages 1..N of the iTunes customer-reviews RSS feed for a given App ID,
parses the Atom XML, and writes the raw reviews to CSV and JSON. The first
<entry> of each feed is app metadata, not a review, so it is skipped.

This script ONLY fetches and structures raw data. It performs no analysis —
the calling agent (or another LLM) reads the JSON and does the 6-dimension
analysis. Keeping fetch and analysis separate means the expensive network step
runs once and its output can be re-analyzed in any language without re-fetching.

Usage:
    python3 fetch_reviews.py --app-id 389801252 [--country us] [--pages 10] \
        [--out-dir ./out] [--prefix reviews]

Output files (in --out-dir):
    <prefix>.csv   — one row per review (default: reviews.csv)
    <prefix>.json  — {meta:{...}, reviews:[...]} (default: reviews.json)

Exit codes:
    0  success (reviews written; 0 reviews is still success, just flagged)
    2  network/HTTP error on page 1 (nothing fetched)
    3  bad arguments
"""

import argparse
import csv
import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ATOM = "{http://www.w3.org/2005/Atom}"
IM = "{http://itunes.apple.com/rss}"

FEED_URL = (
    "https://itunes.apple.com/{country}/rss/customerreviews/"
    "page={page}/id={app_id}/sortby=mostrecent/xml"
)

# The reviews feed's root title is generic ("iTunes Store: Customer Reviews")
# and contains no app name, so we resolve the real name from the Lookup API.
LOOKUP_URL = "https://itunes.apple.com/lookup?id={app_id}&country={country}"

# Reviews are written with these columns, in this order.
FIELDS = ["review_id", "author", "rating", "title", "body", "app_version", "date"]


def _text(node):
    """Return stripped text of an element, or '' if missing/empty."""
    if node is None or node.text is None:
        return ""
    return node.text.strip()


def fetch_page(country, app_id, page, timeout=30):
    """Return the decoded XML body for one feed page, or raise urllib errors."""
    url = FEED_URL.format(country=country, page=page, app_id=app_id)
    req = urllib.request.Request(
        url, headers={"User-Agent": "app-store-review-analyzer/1.0"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_app_name(country, app_id, timeout=15):
    """Best-effort app name via the iTunes Lookup API. Returns '' on any failure."""
    url = LOOKUP_URL.format(app_id=app_id, country=country)
    req = urllib.request.Request(
        url, headers={"User-Agent": "app-store-review-analyzer/1.0"}
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        results = data.get("results", [])
        if results:
            return results[0].get("trackName", "") or ""
    except (urllib.error.HTTPError, urllib.error.URLError, ValueError):
        pass
    return ""


def parse_entries(xml_text):
    """Parse one feed page into a list of review dicts.

    Each review <entry> carries an im:rating. Some feeds prepend an app-metadata
    entry that has no rating; others start straight at the first review. Rather
    than blindly skipping entry[0] (which would drop a real review on the second
    feed shape), we key on the presence of im:rating — anything without one is
    not a review and is skipped.
    """
    root = ET.fromstring(xml_text)
    entries = root.findall(f"{ATOM}entry")
    reviews = []

    for entry in entries:
        rating_node = entry.find(f"{IM}rating")
        if rating_node is None:
            # App-metadata entry or non-review element — skip.
            continue

        author = entry.find(f"{ATOM}author")
        author_name = _text(author.find(f"{ATOM}name")) if author is not None else ""

        reviews.append(
            {
                "review_id": _text(entry.find(f"{ATOM}id")),
                "author": author_name,
                "rating": _text(rating_node),
                "title": _text(entry.find(f"{ATOM}title")),
                "body": _text(entry.find(f"{ATOM}content")),
                "app_version": _text(entry.find(f"{IM}version")),
                "date": _text(entry.find(f"{ATOM}updated")),
            }
        )

    return reviews


def collect(country, app_id, max_pages):
    """Walk pages until empty/error. Returns (app_name, reviews, pages_fetched)."""
    app_name = fetch_app_name(country, app_id)
    all_reviews = []
    pages_fetched = 0

    for page in range(1, max_pages + 1):
        try:
            xml_text = fetch_page(country, app_id, page)
        except (urllib.error.HTTPError, urllib.error.URLError) as exc:
            if page == 1:
                # Could not fetch anything — fatal.
                raise
            # Later pages often 4xx once reviews run out; that's a normal stop.
            sys.stderr.write(f"[info] stopping at page {page}: {exc}\n")
            break

        try:
            reviews = parse_entries(xml_text)
        except ET.ParseError as exc:
            sys.stderr.write(f"[warn] could not parse page {page}: {exc}\n")
            break

        pages_fetched = page
        if not reviews:
            # Empty page → no more reviews to collect.
            break
        all_reviews.extend(reviews)

    return app_name, all_reviews, pages_fetched


def dedupe(reviews):
    """Drop duplicate reviews by review_id, preserving first-seen order."""
    seen = set()
    out = []
    for r in reviews:
        rid = r["review_id"]
        if rid and rid in seen:
            continue
        seen.add(rid)
        out.append(r)
    return out


def write_outputs(out_dir, prefix, meta, reviews):
    import os

    os.makedirs(out_dir, exist_ok=True)
    # `prefix` is the base filename, not a "<prefix>_reviews" stem — keeping it
    # plain avoids the awkward "reviews_reviews.csv" doubling.
    csv_path = os.path.join(out_dir, f"{prefix}.csv")
    json_path = os.path.join(out_dir, f"{prefix}.json")

    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for r in reviews:
            writer.writerow(r)

    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump({"meta": meta, "reviews": reviews}, fh, ensure_ascii=False, indent=2)

    return csv_path, json_path


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fetch App Store reviews via RSS.")
    parser.add_argument("--app-id", required=True, help="Numeric App Store App ID")
    parser.add_argument("--country", default="us", help="ISO 2-letter country (default: us)")
    parser.add_argument("--pages", type=int, default=10, help="Max pages to fetch (default: 10)")
    parser.add_argument("--out-dir", default=".", help="Output directory (default: .)")
    parser.add_argument(
        "--prefix",
        default="reviews",
        help="Base output filename (writes <prefix>.csv and <prefix>.json; default: reviews)",
    )
    args = parser.parse_args(argv)

    if not args.app_id.isdigit():
        sys.stderr.write(f"[error] --app-id must be numeric, got: {args.app_id}\n")
        return 3

    try:
        app_name, reviews, pages_fetched = collect(args.country, args.app_id, args.pages)
    except (urllib.error.HTTPError, urllib.error.URLError) as exc:
        sys.stderr.write(f"[error] failed to fetch page 1: {exc}\n")
        return 2

    reviews = dedupe(reviews)
    dates = [r["date"] for r in reviews if r["date"]]
    meta = {
        "app_id": args.app_id,
        "app_name": app_name,
        "country": args.country,
        "pages_fetched": pages_fetched,
        "total_reviews": len(reviews),
        "date_oldest": min(dates) if dates else "",
        "date_newest": max(dates) if dates else "",
    }

    csv_path, json_path = write_outputs(args.out_dir, args.prefix, meta, reviews)

    # Machine-readable summary on stdout for the calling agent.
    summary = {**meta, "csv_path": csv_path, "json_path": json_path}
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    if len(reviews) == 0:
        sys.stderr.write("[warn] 0 reviews collected — check App ID / country.\n")
    elif len(reviews) < 10:
        sys.stderr.write(f"[warn] only {len(reviews)} reviews — small sample.\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
