"""
llm_judge_course_relevance.py

Automates relevance rating using GPT-4o-mini (same model already used
elsewhere in this project), as a complement to -- not a replacement for --
manual human rating. Useful for:
1. Rating pairs a human hasn't gotten to yet
2. Cross-checking agreement between human and LLM ratings (inter-rater
   reliability), which is itself a citable piece of evaluation evidence
3. Rapidly re-rating after any change to courses_master.json

LIMITATION (be upfront about this in your report): this uses the same
class of model (GPT-4o-mini) that other parts of the system rely on. It is
not evaluating its own output directly -- the skill-course matching itself
is pure embedding cosine similarity, not LLM-generated -- but it is not
fully independent evidence either. Best used ALONGSIDE human ratings, with
agreement/disagreement reported, rather than as a sole source of truth.

Usage:
    python llm_judge_course_relevance.py course_match_validation.csv
"""

import csv
import sys
import os
import json
import time
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

PROMPT_TEMPLATE = """You are evaluating whether an online course is relevant to a specific ICT skill.

Skill: "{skill}"
Course title: "{course}"

Rate how well this course would actually teach the stated skill. Respond with EXACTLY one word:
- "Relevant" if the course clearly and directly teaches this skill
- "Partial" if the course is related but not squarely on-topic (e.g. broader or narrower scope)
- "Irrelevant" if the course has no meaningful connection to the skill

Respond with only the single word, nothing else."""


def judge_pair(skill: str, course: str) -> str:
    prompt = PROMPT_TEMPLATE.format(skill=skill, course=course)
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )
    answer = response.choices[0].message.content.strip()
    if answer not in ("Relevant", "Partial", "Irrelevant"):
        # Model didn't follow format exactly -- try to salvage a match
        for option in ("Relevant", "Partial", "Irrelevant"):
            if option.lower() in answer.lower():
                return option
        return "Irrelevant"  # safest fallback if genuinely unparseable
    return answer


def main(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)

    out_path = path.replace(".csv", "_llm_judged.csv")
    fieldnames = list(rows[0].keys())
    if "llm_rating" not in fieldnames:
        fieldnames.append("llm_rating")

    for i, row in enumerate(rows):
        # Skip fallback rows -- there's no actual course to judge
        if row["course_name"].startswith("Search '"):
            row["llm_rating"] = ""
            continue
        rating = judge_pair(row["skill"], row["course_name"])
        row["llm_rating"] = rating
        print(f"[{i+1}/{len(rows)}] {row['skill']} -> {row['course_name'][:50]}: {rating}")
        time.sleep(0.1)  # light rate-limit courtesy

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nSaved: {out_path}")

    # If human ratings already exist, report agreement
    human_rated = [r for r in rows if r.get("relevance_rating", "").strip()]
    if human_rated:
        agree = sum(
            1 for r in human_rated
            if r["relevance_rating"].strip().lower() == r["llm_rating"].strip().lower()
        )
        print(f"\nHuman vs LLM agreement: {agree}/{len(human_rated)} "
              f"({agree/len(human_rated):.1%})")


if __name__ == "__main__":
    main(sys.argv[1])