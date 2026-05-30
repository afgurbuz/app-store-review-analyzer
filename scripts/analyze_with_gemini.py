#!/usr/bin/env python3
"""Run the six-dimension review analysis through the Gemini CLI instead of the
host agent — a standalone path for when you want the analysis done by Gemini.

Why a script and not an API call: the user has the `gemini` CLI installed and
authenticated, so we shell out to it rather than managing API keys. The script
assembles a self-contained prompt (the analysis spec + the deterministic stats +
the raw reviews) and pipes it to Gemini over stdin, then saves whatever Gemini
returns as the markdown report.

Prerequisites:
    - `gemini` CLI on PATH and authenticated (test: `gemini --skip-trust -p "OK"`).

Usage:
    python3 analyze_with_gemini.py --in reviews.json \
        --spec ../references/analysis-spec.md \
        --language TR --out report.md [--stats stats.json] [--model gemini-2.5-pro]

The spec path defaults to the bundled references/analysis-spec.md relative to
this script, so usually you only need --in, --language, and --out.
"""

import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SPEC = os.path.normpath(os.path.join(HERE, "..", "references", "analysis-spec.md"))

PROMPT_HEADER = """You are an expert mobile app analyst. Analyze the App Store reviews provided \
below and produce the full six-dimension report.

Output language: {language} (write the ENTIRE report in this language; keep \
review quotes verbatim in their original language).

Follow this specification exactly — it defines the six dimensions, the rounding \
rules, and the required markdown report template. Output ONLY the final markdown \
report, nothing else.

===== ANALYSIS SPECIFICATION =====
{spec}

===== APP METADATA =====
{meta}

===== PRECOMPUTED DETERMINISTIC STATS (use these exact numbers) =====
{stats}

===== RAW REVIEWS (JSON) =====
{reviews}
"""


def build_prompt(reviews_data, spec_text, stats_text, language):
    meta = reviews_data.get("meta", {})
    reviews = reviews_data.get("reviews", [])
    # Trim each review body to keep the prompt manageable while preserving signal.
    compact = [
        {
            "rating": r.get("rating"),
            "title": r.get("title", ""),
            "body": (r.get("body", "") or "")[:600],
            "version": r.get("app_version", ""),
            "date": (r.get("date", "") or "")[:10],
        }
        for r in reviews
    ]
    return PROMPT_HEADER.format(
        language=language,
        spec=spec_text.strip(),
        meta=json.dumps(meta, ensure_ascii=False, indent=2),
        stats=stats_text.strip() if stats_text else "(none provided — compute as needed)",
        reviews=json.dumps(compact, ensure_ascii=False),
    )


def run_gemini(prompt, model):
    cmd = ["gemini", "--skip-trust"]
    if model:
        cmd += ["-m", model]
    try:
        proc = subprocess.run(
            cmd, input=prompt, capture_output=True, text=True, timeout=600
        )
    except FileNotFoundError:
        sys.stderr.write("[error] `gemini` CLI not found on PATH.\n")
        return None
    except subprocess.TimeoutExpired:
        sys.stderr.write("[error] gemini timed out after 600s.\n")
        return None
    if proc.returncode != 0:
        sys.stderr.write(f"[error] gemini exited {proc.returncode}: {proc.stderr[-500:]}\n")
        return None
    return proc.stdout


def clean_output(text):
    """Strip Gemini CLI's incidental warning lines and code-fence wrappers."""
    lines = text.splitlines()
    noise = ("Warning:", "Ripgrep is not available", "MCP issues detected",
             "Loaded cached", "Data collection")
    lines = [ln for ln in lines if not ln.strip().startswith(noise)]
    out = "\n".join(lines).strip()
    if out.startswith("```"):
        out = out.split("\n", 1)[-1]
        if out.rstrip().endswith("```"):
            out = out.rstrip()[:-3]
    return out.strip() + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Analyze reviews via the Gemini CLI.")
    parser.add_argument("--in", dest="infile", required=True, help="Path to reviews.json")
    parser.add_argument("--spec", default=DEFAULT_SPEC, help="Path to analysis-spec.md")
    parser.add_argument("--stats", default=None, help="Optional path to stats.json")
    parser.add_argument("--language", default="EN", help="Report language (e.g. EN, TR)")
    parser.add_argument("--out", required=True, help="Path to write the markdown report")
    parser.add_argument("--model", default=None, help="Gemini model id (optional)")
    args = parser.parse_args(argv)

    with open(args.infile, encoding="utf-8") as fh:
        reviews_data = json.load(fh)
    with open(args.spec, encoding="utf-8") as fh:
        spec_text = fh.read()
    stats_text = None
    if args.stats and os.path.exists(args.stats):
        with open(args.stats, encoding="utf-8") as fh:
            stats_text = fh.read()

    prompt = build_prompt(reviews_data, spec_text, stats_text, args.language)
    sys.stderr.write(f"[info] sending {len(reviews_data.get('reviews', []))} reviews to gemini ...\n")
    output = run_gemini(prompt, args.model)
    if output is None:
        return 2

    report = clean_output(output)
    with open(args.out, "w", encoding="utf-8") as fh:
        fh.write(report)
    sys.stderr.write(f"[ok] wrote {args.out} ({len(report)} chars)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
