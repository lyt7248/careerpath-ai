"""
compute_match_precision.py

Reads a rated skill-course CSV and computes:
1. Overall precision (Relevant + 0.5*Partial) / Total rated
2. A breakdown by match_score band, to show whether higher similarity
   scores actually correlate with higher rated relevance (validating that
   match_score is a meaningful confidence signal, not just a number).

Works with EITHER:
- A manually-filled 'relevance_rating' column, OR
- An 'llm_rating' column produced by llm_judge_course_relevance.py

If both are present, 'relevance_rating' takes priority per row (so you can
mix: use human ratings where you've done them, LLM ratings elsewhere).

Usage:
    python compute_match_precision.py course_match_validation_rated.csv
    python compute_match_precision.py course_match_validation_llm_judged.csv
"""

import csv
import sys

WEIGHTS = {"relevant": 1.0, "partial": 0.5, "irrelevant": 0.0}


def get_rating(row: dict) -> str:
    """Prefer a human rating if present, else fall back to the LLM rating."""
    human = row.get("relevance_rating", "").strip()
    if human:
        return human
    return row.get("llm_rating", "").strip()


def main(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    rated = [r for r in rows if get_rating(r)]
    unrated = len(rows) - len(rated)
    if unrated:
        print(f"NOTE: {unrated} rows have no rating (fallback rows with no "
              f"real course, or not yet rated)\n")

    if not rated:
        print("No rated rows found (checked both 'relevance_rating' and "
              "'llm_rating' columns).")
        return

    total_score = 0
    counts = {"relevant": 0, "partial": 0, "irrelevant": 0, "other": 0}

    for r in rated:
        rating = get_rating(r).lower()
        if rating in WEIGHTS:
            total_score += WEIGHTS[rating]
            counts[rating] += 1
        else:
            counts["other"] += 1
            print(f"  Unrecognised rating '{get_rating(r)}' for "
                  f"'{r['skill']}' -> '{r['course_name']}' (skipped)")

    n_valid = len(rated) - counts["other"]
    precision = total_score / n_valid if n_valid else 0

    print(f"Total pairs rated: {len(rated)} (of {len(rows)} total)")
    print(f"  Relevant:   {counts['relevant']}")
    print(f"  Partial:    {counts['partial']}")
    print(f"  Irrelevant: {counts['irrelevant']}")
    print(f"\nOverall precision: {precision:.1%}")
    print("(Precision = (Relevant + 0.5*Partial) / Total rated pairs)")

    print("\n--- Precision by match_score band ---")
    bands = [(0.75, 1.01), (0.60, 0.75), (0.50, 0.60), (0.0, 0.50)]
    for lo, hi in bands:
        band_rows = [
            r for r in rated
            if r.get("match_score") and lo <= float(r["match_score"]) < hi
        ]
        if not band_rows:
            continue
        band_score = sum(WEIGHTS.get(get_rating(r).lower(), 0) for r in band_rows)
        band_precision = band_score / len(band_rows)
        label = f"{lo:.2f}-{hi:.2f}" if hi < 1.01 else f">= {lo:.2f}"
        print(f"  score {label}: {band_precision:.1%} precision "
              f"(n={len(band_rows)})")


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "course_match_validation_rated.csv"
    main(path)