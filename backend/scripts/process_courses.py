# scripts/process_courses.py
# Preprocesses Coursera Course Dataset into skill-to-course mapping
# Source: kaggle.com/datasets/siddharthm1698/coursera-course-dataset
# Skills sourced from data/role_skills.json (ONET-generated, not hardcoded)

import pandas as pd
import json
import re
import os

INPUT_PATH   = "raw_data/coursea_data.csv"
SKILLS_PATH  = "data/role_skills.json"
OUTPUT_PATH  = "data/courses_master.json"


def load_all_skills_from_role_skills() -> dict:
    """
    Extract all unique skills from role_skills.json and generate
    keyword lists automatically from the skill names themselves.
    Returns: { skill_name: [keywords] }
    """
    with open(SKILLS_PATH, encoding="utf-8") as f:
        data = json.load(f)

    skill_keywords = {}

    for role in data.get("roles", []):
        all_skills = (
            role.get("required_skills", []) +
            role.get("advanced_skills", [])
        )
        for skill in all_skills:
            if skill in skill_keywords:
                continue

            # Auto-generate keywords from skill name
            skill_lower = skill.lower()
            keywords = [skill_lower]

            # Add individual words longer than 2 chars as extra keywords
            words = [w for w in skill_lower.split() if len(w) > 2]
            keywords.extend(words)

            # Deduplicate
            keywords = list(dict.fromkeys(keywords))
            skill_keywords[skill] = keywords

    return skill_keywords


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    return re.sub(r'\s+', ' ', str(text)).strip()


def parse_enrollment(val: str) -> int:
    if not isinstance(val, str):
        return 0
    val = val.lower().replace(",", "").strip()
    if val.endswith("k"):
        return int(float(val[:-1]) * 1000)
    elif val.endswith("m"):
        return int(float(val[:-1]) * 1_000_000)
    try:
        return int(val)
    except Exception:
        return 0


def skill_matches(keywords: list, title: str) -> bool:
    title_lower = title.lower()
    return any(kw in title_lower for kw in keywords)


def process():
    print("Step 1 — Loading skills from role_skills.json...")
    target_skills = load_all_skills_from_role_skills()
    print(f"  Total unique skills found: {len(target_skills)}")
    print(f"  Sample skills: {list(target_skills.keys())[:8]}")

    print("\nStep 2 — Loading Coursera dataset...")
    df = None
    for enc in ["utf-8", "latin-1", "cp1252"]:
        try:
            df = pd.read_csv(INPUT_PATH, encoding=enc)
            break
        except Exception:
            continue

    if df is None:
        print("ERROR: Could not read Coursera CSV.")
        return

    df.columns = df.columns.str.strip()
    df = df.fillna("")
    df = df.rename(columns={
        "course_title":             "title",
        "course_organization":      "provider",
        "course_difficulty":        "level",
        "course_Certificate_type":  "cert_type",
        "course_rating":            "rating",
        "course_students_enrolled": "enrolled"
    })

    df["enrolled_num"] = df["enrolled"].apply(parse_enrollment)
    df["title"]        = df["title"].apply(clean_text)
    df["provider"]     = df["provider"].apply(clean_text)
    df["level"]        = df["level"].apply(clean_text)

    # Sort by popularity so top results are most enrolled
    df = df.sort_values(
        "enrolled_num", ascending=False
    ).reset_index(drop=True)

    print(f"  Total Coursera courses loaded: {len(df)}")

    print("\nStep 3 — Matching skills to courses...")
    skill_to_courses = {}
    matched_count  = 0
    fallback_count = 0

    for skill, keywords in target_skills.items():
        mask = df["title"].apply(
            lambda t: skill_matches(keywords, t)
        )
        matched_df = df[mask]

        if not matched_df.empty:
            courses = []
            seen_titles = set()
            for _, row in matched_df.iterrows():
                title = row["title"]
                if title not in seen_titles:
                    level = row["level"]
                    display_name = (
                        f"{title} ({level})"
                        if level and level not in ("", "nan", "Mixed")
                        else title
                    )
                    courses.append({
                        "name":     display_name,
                        "platform": "Coursera",
                        "provider": row["provider"],
                        "level":    level,
                        "rating":   str(row["rating"])
                    })
                    seen_titles.add(title)
                if len(courses) >= 2:
                    break

            skill_to_courses[skill] = courses
            matched_count += 1
            top = courses[0]["name"]
            safe = top[:65].encode('ascii', errors='replace').decode('ascii')
            print(f"  [OK] {skill}: {safe}")

        else:
            skill_to_courses[skill] = [{
                "name":     f"Search '{skill}' courses",
                "platform": "Coursera / Udemy / LinkedIn Learning",
                "provider": "",
                "level":    "",
                "rating":   ""
            }]
            fallback_count += 1
            print(f"  [--] {skill}: no match, fallback generated")

    print("\nStep 4 — Saving courses_master.json...")

    # Load role names for metadata
    with open(SKILLS_PATH, encoding="utf-8") as f:
        roles_data = json.load(f)
    role_names = [r["title"] for r in roles_data.get("roles", [])]

    output = {
        "metadata": {
            "source":          "Coursera Course Dataset",
            "kaggle_dataset":  "siddharthm1698/coursera-course-dataset",
            "skills_source":   "data/role_skills.json (ONET Jul 2024 – Jun 2025)",
            "roles_covered":   role_names,
            "original_rows":   len(df),
            "total_skills_mapped":     len(skill_to_courses),
            "skills_with_real_courses": matched_count,
            "skills_using_fallback":    fallback_count,
            "platform":        "Coursera",
            "matching_method": (
                "Keyword matching on course_title using "
                "auto-generated keywords from skill names"
            )
        },
        "courses": skill_to_courses
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2)

    print(f"\nSaved: {OUTPUT_PATH}")
    print(f"Skills with real Coursera courses: {matched_count}")
    print(f"Skills using fallback suggestion:  {fallback_count}")
    print()
    print("Sample output:")
    for skill in list(skill_to_courses.keys())[:6]:
        safe = skill_to_courses[skill][0]['name'][:65].encode('ascii', errors='replace').decode('ascii')
        print(f"  {skill} -> {safe}")


if __name__ == "__main__":
    process()