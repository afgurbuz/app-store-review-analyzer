# Analysis Specification

The full definition of the six analyses, the analysis-results JSON schema, and
the markdown report template. Read this before analyzing.

## The six dimensions

### 1. Sentiment Analysis
Classify each review as **Positive**, **Negative**, or **Neutral** using both the
star rating and the text. Rating alone is a weak signal — a 3★ with "love it but
crashes" reads differently than a flat 3★. As a baseline, 4–5★ leans Positive,
1–2★ leans Negative, 3★ leans Neutral, but let the text override when it clearly
disagrees.
- Output: count and % for each of the three categories.
- Include 2 example reviews per category: title + first 100 characters of body.

### 2. Theme & Topic Clustering
Map each review to one or more of these themes:
- **UI/UX** — design, navigation, visual complaints or praise
- **Performance** — speed, crashes, freezing, battery
- **Features** — missing features, feature requests, feature praise
- **Pricing** — subscription, in-app purchases, value for money
- **Customer Support** — response quality, help, communication
- **Bugs** — specific errors, broken functionality
- **Onboarding** — first-time experience, setup, tutorial
- **Other** — anything that doesn't fit above

A review can belong to multiple themes, so theme counts may sum to more than the
review total — that's expected; note it if it might confuse the reader.
- Output per theme: theme name, review count, % (of total reviews), top 3
  verbatim complaints/praises.

### 3. Rating Distribution & Trend
- Output: count and % for each star rating, 1★ through 5★.
- Weighted average rating = Σ(rating × count) / total, rounded to 2 decimals.
- Trend: group reviews by calendar month (from the `date` field), show the
  average rating per month for the last 6 months that have data.
- Reality check: Apple's RSS feed returns at most ~500 recent reviews. For a
  high-volume app, those 500 may all fall within a few days, so a 6-month trend
  simply isn't available — state that plainly (e.g. a `trend_note`) rather than
  implying a trend from one month. For low-volume apps the window can span many
  months and the trend is meaningful.
- **Version-based analysis.** `compute_stats.py` also produces a per-version
  breakdown (average rating + count per `app_version`) and flags
  version-over-version regressions (drops ≥ 0.3★ between versions that each have
  ≥ 5 reviews). This answers "which release tanked the rating?" — call it out in
  the report when there are regressions, since it's directly actionable for the
  product team. Reference the version, the drop, and an example complaint from
  that version.

> All of dimension 3 — distribution, weighted average, monthly trend, drops, and
> version breakdown/regressions — is computed exactly by `compute_stats.py` into
> `stats.json`. Use those numbers verbatim rather than recomputing by hand.

### 4. Competitor Mentions
Scan review text for named competitor apps or comparison phrasing: "better than",
"unlike", "switched from", "used to use", "compared to", "instead of", and
translated equivalents when reviews are non-English.
- Output: each mentioned competitor with mention frequency.
- Include the sentence in which each was mentioned (verbatim).
- If none: state "No competitor mentions detected." (or the TR equivalent).

### 5. Feature Requests
Extract reviews that explicitly ask for new features or improvements. Trigger
phrases: "please add", "wish it had", "would be great if", "needs", "missing",
"should have", "I want", plus translated equivalents.
- Group semantically similar requests (e.g. "dark mode" + "night theme").
- Output: top 10 grouped requests, ranked by frequency of similar mentions, with
  an estimated mention count each.

### 6. Critical Issues Detection
Flag urgent problems:
- App crashes or won't open
- Data loss or security concerns
- Payment / subscription errors
- Sudden rating drops (month-over-month average drop ≥ 0.5★)
- Output per issue: short label, severity (**HIGH** / **MEDIUM**), affected
  review count, one example quote (verbatim).
- If none: state "No critical issues detected." (or the TR equivalent).

## Analysis-results JSON schema

Write `<prefix>_analysis.json` with this shape (values illustrative):

```json
{
  "meta": {
    "app_id": "389801252",
    "app_name": "Instagram",
    "total_reviews": 487,
    "date_oldest": "2026-01-02T...",
    "date_newest": "2026-05-28T...",
    "report_language": "EN",
    "generated": "2026-05-30"
  },
  "sentiment": {
    "positive": {"count": 0, "pct": 0.0},
    "negative": {"count": 0, "pct": 0.0},
    "neutral":  {"count": 0, "pct": 0.0},
    "examples": {
      "positive": [{"title": "", "snippet": ""}],
      "negative": [{"title": "", "snippet": ""}],
      "neutral":  [{"title": "", "snippet": ""}]
    }
  },
  "themes": [
    {"theme": "Bugs", "count": 0, "pct": 0.0, "top_quotes": ["", "", ""]}
  ],
  "ratings": {
    "distribution": {"1": {"count": 0, "pct": 0.0}, "2": {}, "3": {}, "4": {}, "5": {}},
    "weighted_average": 0.00,
    "monthly_trend": [{"month": "2026-05", "avg_rating": 0.00, "count": 0}],
    "version_breakdown": [{"version": "8.0.1", "avg_rating": 0.00, "count": 0, "pct": 0.0}],
    "version_regressions": [
      {"version": "8.0.1", "prev_version": "7.4.1", "avg": 1.90, "prev_avg": 3.28, "delta": -1.38}
    ]
  },
  "competitors": [
    {"name": "", "frequency": 0, "example_sentence": ""}
  ],
  "feature_requests": [
    {"rank": 1, "request": "", "estimated_mentions": 0}
  ],
  "critical_issues": [
    {"issue": "", "severity": "HIGH", "count": 0, "example_quote": ""}
  ],
  "executive_summary": ""
}
```

Empty arrays are valid (e.g. `"competitors": []` when none found).

## Markdown report template

Write `<prefix>_report.md` using exactly this structure, translated into the
user's chosen language (labels too). Keep the section order.

```markdown
# App Store Review Analysis
**App:** {app_name}
**App ID:** {app_id}
**Total Reviews Analyzed:** {n}
**Date Range:** {oldest} → {newest}
**Report Language:** {TR/EN}
**Generated:** {today's date}

---

## 1. Sentiment Overview
[table: Positive / Negative / Neutral — count + %]
[2 example reviews per category: title + first 100 chars]

## 2. Theme Breakdown
[table: Theme | Count | % | Top Issues/Quotes]

## 3. Rating Distribution & Trend
[table: ★1 through ★5 with counts and %]
[Weighted average: X.XX]
[Monthly trend table — last 6 months with data]
[Version regressions, if any: which version dropped the rating, by how much, with an example complaint]

## 4. Competitor Mentions
[list: competitor — frequency — example sentence]
[If none: "No competitor mentions detected."]

## 5. Top Feature Requests
[ranked list 1–10 with estimated mention count]

## 6. Critical Issues
[list/table: Issue | Severity | Count | Example Quote]
[If none: "No critical issues detected."]

---

## Executive Summary
3–5 sentences: overall reception, biggest strengths, most urgent problems, and
the single top recommended action for the product team.
```

## Turkish label reference

When the report language is TR, use natural Turkish headings, e.g.:
- "App Store Yorum Analizi", "Toplam İncelenen Yorum", "Tarih Aralığı"
- "Duygu Analizi" (Pozitif / Negatif / Nötr)
- "Tema Dağılımı", "Puan Dağılımı ve Trend", "Ağırlıklı Ortalama"
- "Rakip Uygulama Bahsedilmeleri", "En Çok İstenen Özellikler", "Kritik Sorunlar"
- "Yönetici Özeti"
- "Rakip uygulama bahsi tespit edilmedi.", "Kritik sorun tespit edilmedi."
Translate review quotes? No — keep quotes verbatim in their original language;
translate only the surrounding report text.
