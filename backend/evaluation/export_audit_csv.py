"""
export_audit_csv.py

Generates a rating-ready CSV directly from the actual courses_master.json,
covering every skill and every matched course (not just the top-1 shown in
console logs). This replaces manual transcription from console output,
which is more error-prone and doesn't capture 2nd-ranked matches.

Usage:
    python export_audit_csv.py data/courses_master.json evaluation/audit.csv
"""

import json
import csv
import sys


def main(json_path, csv_path):
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    rows = []
    for skill, course_list in data["courses"].items():
        for c in course_list:
            rows.append({
                "skill": skill,
                "course_name": c.get("name", ""),
                "match_score": c.get("match_score", ""),
                "url": c.get("url", ""),
                "duration_weeks": c.get("duration_weeks", ""),
                "relevance_rating": ""  # to be filled in manually
            })

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "skill", "course_name", "match_score", "url",
            "duration_weeks", "relevance_rating"
        ])
        writer.writeheader()
        writer.writerows(rows)

    matched = sum(1 for r in rows if r["match_score"])
    fallback = len(rows) - matched
    print(f"Exported {len(rows)} total rows ({matched} matched, {fallback} fallback) to {csv_path}")


if __name__ == "__main__":
    json_path = sys.argv[1] if len(sys.argv) > 1 else "data/courses_master.json"
    csv_path = sys.argv[2] if len(sys.argv) > 2 else "evaluation/audit.csv"
    main(json_path, csv_path)