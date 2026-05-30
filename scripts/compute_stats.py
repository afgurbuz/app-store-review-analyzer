#!/usr/bin/env python3
"""Compute the deterministic parts of a review analysis from a reviews JSON.

The semantic dimensions (sentiment nuance, theme assignment, grouping feature
requests) are judgment calls best left to the analyzing model. But the numeric
backbone — rating distribution, weighted average, monthly trend, and the
per-version breakdown that surfaces release regressions — is pure arithmetic.
Doing it here makes those numbers exact and reproducible instead of tallied by
hand, and frees the model to spend its effort on interpretation.

Reads the `reviews.json` produced by fetch_reviews.py and writes `stats.json`.

Usage:
    python3 compute_stats.py --in reviews.json [--out stats.json] [--trend-months 6]

stats.json shape:
    {
      "total_reviews": int,
      "rating_distribution": {"1": {"count","pct"}, ... "5": {...}},
      "weighted_average": float,                 # 2 decimals
      "sentiment_baseline": {"positive","negative","neutral": {count,pct}},
      "monthly_trend_all": [{"month","avg_rating","count"} ...],
      "monthly_trend_recent": [...],             # last N months with data
      "monthly_drops": [{"from","to","delta"} ...],   # MoM drops >= 0.5
      "version_breakdown": [{"version","avg_rating","count","pct"} ...],
      "version_regressions": [{"version","prev_version","avg","prev_avg","delta"} ...]
    }
"""

import argparse
import collections
import json
import sys


def pct(part, whole):
    return round(part / whole * 100, 1) if whole else 0.0


def rating_distribution(reviews):
    n = len(reviews)
    counts = collections.Counter(int(r["rating"]) for r in reviews if r.get("rating"))
    return {str(s): {"count": counts.get(s, 0), "pct": pct(counts.get(s, 0), n)} for s in range(1, 6)}


def weighted_average(reviews):
    vals = [int(r["rating"]) for r in reviews if r.get("rating")]
    return round(sum(vals) / len(vals), 2) if vals else 0.0


def sentiment_baseline(reviews):
    """Rating-only baseline: 4-5 positive, 1-2 negative, 3 neutral.

    This is a floor, not the final answer — the model should override per-text
    when the wording clearly disagrees with the stars. We expose it so the model
    has a deterministic anchor and can report how far its judgment moved from it.
    """
    n = len(reviews)
    pos = sum(1 for r in reviews if r.get("rating") and int(r["rating"]) >= 4)
    neg = sum(1 for r in reviews if r.get("rating") and int(r["rating"]) <= 2)
    neu = n - pos - neg
    return {
        "positive": {"count": pos, "pct": pct(pos, n)},
        "negative": {"count": neg, "pct": pct(neg, n)},
        "neutral": {"count": neu, "pct": pct(neu, n)},
    }


def monthly_trend(reviews, recent_months):
    buckets = collections.defaultdict(list)
    for r in reviews:
        month = (r.get("date") or "")[:7]  # YYYY-MM
        if month and r.get("rating"):
            buckets[month].append(int(r["rating"]))
    months = sorted(buckets)
    full = [
        {"month": m, "avg_rating": round(sum(buckets[m]) / len(buckets[m]), 2), "count": len(buckets[m])}
        for m in months
    ]
    recent = full[-recent_months:]
    # Month-over-month drops >= 0.5 across the full series.
    drops = []
    for a, b in zip(full, full[1:]):
        delta = round(b["avg_rating"] - a["avg_rating"], 2)
        if delta <= -0.5:
            drops.append({"from": a["month"], "to": b["month"], "delta": delta})
    return full, recent, drops


def version_breakdown(reviews):
    """Average rating and volume per app version, plus regression flags.

    "Which release tanked the rating?" is one of the most actionable questions a
    product team can ask of reviews, and the feed already carries app_version, so
    we surface it directly. Versions are sorted naturally (1.2.10 after 1.2.9).
    Regressions compare each version to the previous one in that order.
    """
    n = len(reviews)
    buckets = collections.defaultdict(list)
    for r in reviews:
        v = (r.get("app_version") or "").strip()
        if v and r.get("rating"):
            buckets[v].append(int(r["rating"]))

    def version_key(v):
        # Split on dots; numeric parts sort numerically, others lexically.
        parts = []
        for p in v.replace("-", ".").split("."):
            parts.append((0, int(p)) if p.isdigit() else (1, p))
        return parts

    ordered = sorted(buckets, key=version_key)
    breakdown = [
        {
            "version": v,
            "avg_rating": round(sum(buckets[v]) / len(buckets[v]), 2),
            "count": len(buckets[v]),
            "pct": pct(len(buckets[v]), n),
        }
        for v in ordered
    ]

    # Flag version-over-version average drops >= 0.3, but only when both
    # versions have enough reviews (>=5) to be meaningful rather than noise.
    regressions = []
    meaningful = [b for b in breakdown if b["count"] >= 5]
    for prev, cur in zip(meaningful, meaningful[1:]):
        delta = round(cur["avg_rating"] - prev["avg_rating"], 2)
        if delta <= -0.3:
            regressions.append(
                {
                    "version": cur["version"],
                    "prev_version": prev["version"],
                    "avg": cur["avg_rating"],
                    "prev_avg": prev["avg_rating"],
                    "delta": delta,
                }
            )
    return breakdown, regressions


def compute(reviews, recent_months):
    full, recent, drops = monthly_trend(reviews, recent_months)
    breakdown, regressions = version_breakdown(reviews)
    return {
        "total_reviews": len(reviews),
        "rating_distribution": rating_distribution(reviews),
        "weighted_average": weighted_average(reviews),
        "sentiment_baseline": sentiment_baseline(reviews),
        "monthly_trend_all": full,
        "monthly_trend_recent": recent,
        "monthly_drops": drops,
        "version_breakdown": breakdown,
        "version_regressions": regressions,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Compute deterministic review stats.")
    parser.add_argument("--in", dest="infile", required=True, help="Path to reviews.json")
    parser.add_argument("--out", dest="outfile", default=None, help="Path to write stats.json")
    parser.add_argument("--trend-months", type=int, default=6, help="Recent months to include")
    args = parser.parse_args(argv)

    with open(args.infile, encoding="utf-8") as fh:
        data = json.load(fh)
    reviews = data.get("reviews", data if isinstance(data, list) else [])
    if not reviews:
        sys.stderr.write("[warn] no reviews found in input.\n")

    stats = compute(reviews, args.trend_months)
    out = json.dumps(stats, ensure_ascii=False, indent=2)
    if args.outfile:
        with open(args.outfile, "w", encoding="utf-8") as fh:
            fh.write(out)
        sys.stderr.write(f"[ok] wrote {args.outfile}\n")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
