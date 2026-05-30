#!/usr/bin/env python3
"""Add `sentiment` and `themes` columns to the raw reviews so they can be sorted
and filtered in a spreadsheet (Excel / Google Sheets / Numbers).

This is a *fast heuristic* pass, not the model's considered judgment:
  - sentiment is derived from the star rating (4-5 positive, 1-2 negative,
    3 neutral) — reliable enough to filter on, and instant for 500 reviews.
  - themes come from multilingual keyword matching against the same theme set
    the analysis uses (UI/UX, Performance, Features, Pricing, Customer Support,
    Bugs, Onboarding). A review can match several; matches are joined with ';'.
    Anything that matches nothing is tagged "Other".

The point is a workable, filterable table you get for free. When the user needs
labels that reflect the text rather than the stars (e.g. a 5-star that's really
a complaint, or a nuanced theme), the analyzing model can override specific rows
or regenerate this with its own labels — but most filtering use-cases are served
by the heuristic.

Keywords are intentionally lowercase substrings and cover English + Turkish, the
two most common languages for these stores; extend THEME_KEYWORDS as needed.

Usage:
    python3 enrich_csv.py --in reviews.json --out reviews_enriched.csv
"""

import argparse
import csv
import json
import sys

FIELDS = ["review_id", "author", "rating", "title", "body", "app_version", "date"]
OUT_FIELDS = FIELDS + ["sentiment", "themes"]

# Substring keywords per theme, lowercase. English + Turkish.
THEME_KEYWORDS = {
    "UI/UX": [
        "design", "layout", "interface", "navigation", "confusing", "cluttered",
        "ugly", "look", "ui", "ux", "hard to use", "tasar", "arayüz", "kullanışsız",
        "karmaşık", "görünüm", "menü",
    ],
    "Performance": [
        "slow", "lag", "laggy", "freeze", "freezing", "battery", "loading",
        "stuck", "hang", "yavaş", "donuyor", "kasıyor", "açılmıyor", "takılıyor",
        "geç açıl",
    ],
    "Features": [
        "feature", "option", "wish", "add", "missing", "bring back", "would be great",
        "should have", "i want", "need", "özellik", "keşke", "ekleyin", "eksik",
        "olsun", "geri getir", "isterdim",
    ],
    "Pricing": [
        "price", "expensive", "subscription", "paywall", "in-app", "purchase",
        "refund", "money", "free", "ücret", "pahalı", "abonelik", "para", "ücretli",
        "satın al", "bedava",
    ],
    "Customer Support": [
        "support", "customer service", "contact", "help", "no response", "reply",
        "ticket", "destek", "müşteri hizmet", "iletişim", "yardım", "dönüş yap",
        "geri dönüş", "çözüm",
    ],
    "Bugs": [
        "bug", "crash", "error", "broken", "glitch", "doesn't work", "not working",
        "wont open", "won't open", "hata", "çöküyor", "bozuk", "çalışmıyor",
        "giremiyorum", "açılmıyor", "sorun",
    ],
    "Onboarding": [
        "sign up", "signup", "register", "registration", "setup", "tutorial",
        "onboarding", "first time", "log in", "login", "verify", "kayıt", "üye ol",
        "giriş yap", "doğrula", "ilk kez", "kurulum",
    ],
}


def classify_sentiment(rating):
    try:
        r = int(rating)
    except (TypeError, ValueError):
        return "unknown"
    if r >= 4:
        return "positive"
    if r <= 2:
        return "negative"
    return "neutral"


def classify_themes(title, body):
    text = f"{title} {body}".lower()
    hits = [theme for theme, kws in THEME_KEYWORDS.items() if any(k in text for k in kws)]
    return ";".join(hits) if hits else "Other"


def enrich(reviews):
    for r in reviews:
        row = {k: r.get(k, "") for k in FIELDS}
        row["sentiment"] = classify_sentiment(r.get("rating"))
        row["themes"] = classify_themes(r.get("title", ""), r.get("body", ""))
        yield row


def main(argv=None):
    parser = argparse.ArgumentParser(description="Add sentiment/themes columns to reviews CSV.")
    parser.add_argument("--in", dest="infile", required=True, help="Path to reviews.json")
    parser.add_argument("--out", dest="outfile", required=True, help="Path to write enriched CSV")
    args = parser.parse_args(argv)

    with open(args.infile, encoding="utf-8") as fh:
        data = json.load(fh)
    reviews = data.get("reviews", data if isinstance(data, list) else [])

    with open(args.outfile, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=OUT_FIELDS)
        writer.writeheader()
        for row in enrich(reviews):
            writer.writerow(row)

    sys.stderr.write(f"[ok] wrote {args.outfile} ({len(reviews)} rows)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
