# scripts/process_courses.py
# Preprocesses the Coursera Course Dataset (tianyimasf 2023 update of
# siddharthm1698's original) into a skill-to-course mapping.
# Source: github.com/tianyimasf/tidy-tuesday-social-dataset-analysis
#         (scrapping_coursera.py), itself an update of
#         kaggle.com/datasets/siddharthm1698/coursera-course-dataset
# Skills sourced from data/role_skills.json (ONET-generated, not hardcoded)
#
# This dataset includes course_url (a real, direct course link),
# course_time (a stated duration range, e.g. "3 - 6 Months"), and
# course_skills (a list of skills the course actually teaches, scraped
# from the course page) alongside the original fields.
#
# MATCHING METHOD:
# Semantic similarity (all-MiniLM-L6-v2, consistent with skill_gap_agent.py)
# encodes the course title plus its listed skills (when available), not the
# title alone — a course's own stated skills are a stronger signal than a
# marketing-style title, since many titles don't literally contain the
# skill name they teach.

import pandas as pd
import json
import re
import ast
import os
import sys
import threading

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sentence_transformers import SentenceTransformer, util
from utils.ict_acronyms import ICT_ACRONYMS

try:
    from langdetect import detect, DetectorFactory, LangDetectException
    DetectorFactory.seed = 0  # deterministic results across runs
    _LANGDETECT_AVAILABLE = True
except ImportError:
    _LANGDETECT_AVAILABLE = False
    print("WARNING: langdetect not installed (pip install langdetect --break-system-packages). "
          "Non-English course detection will be skipped.")

INPUT_PATH   = "raw_data/coursera_data.csv"
SKILLS_PATH  = "data/role_skills.json"
OUTPUT_PATH  = "data/courses_master.json"

# Same model already used in skill_gap_agent.py, for consistency.
model = SentenceTransformer("all-MiniLM-L6-v2")
_model_lock = threading.Lock()

# Cosine similarity threshold for accepting a skill-course match.
SIMILARITY_THRESHOLD = 0.5

# How many top-scoring courses to keep per skill.
TOP_K_PER_SKILL = 2

ACRONYM_KEY_MAP = ICT_ACRONYMS  # {lowercase acronym: lowercase expansion}


def expand_for_matching(skill: str) -> str:
    """Expand a short acronym skill to its full form before encoding, using
    the shared ICT_ACRONYMS dictionary (also used by skill_gap_agent.py)."""
    key = skill.strip().lower()
    if key in ACRONYM_KEY_MAP:
        return f"{ACRONYM_KEY_MAP[key].title()} ({skill.upper()})"
    words = skill.split()
    changed = False
    out = []
    for w in words:
        wk = w.strip().lower()
        if wk in ACRONYM_KEY_MAP:
            out.append(f"{ACRONYM_KEY_MAP[wk].title()} ({w.upper()})")
            changed = True
        else:
            out.append(w)
    return " ".join(out) if changed else skill


def load_all_skills_from_role_skills() -> dict:
    with open(SKILLS_PATH, encoding="utf-8") as f:
        data = json.load(f)
    skills = {}
    for role in data.get("roles", []):
        all_skills = role.get("required_skills", []) + role.get("advanced_skills", [])
        for skill in all_skills:
            if skill not in skills:
                skills[skill] = skill
    return skills


def clean_text(text) -> str:
    if not isinstance(text, str):
        return ""
    return re.sub(r'\s+', ' ', text).strip()


def parse_count(val) -> int:
    """Parses enrolment/review counts like '1,092,100', '39.3k', '14k', or
    plain '492' into an integer. Returns 0 for missing/unparseable values."""
    if val is None:
        return 0
    val = str(val).strip().lower()
    if not val or val in ("nan", "none"):
        return 0
    val = val.replace(",", "")
    try:
        if val.endswith("k"):
            return int(float(val[:-1]) * 1_000)
        if val.endswith("m"):
            return int(float(val[:-1]) * 1_000_000)
        return int(float(val))
    except (ValueError, TypeError):
        return 0


def parse_list_field(val) -> list:
    """course_skills / course_summary are stored as stringified Python list
    literals (e.g. "['Risk Management', 'Access Control']" or "[]") due to
    how the source CSV was exported. Safely parses these back into real
    lists; returns [] for missing, malformed, or genuinely empty values."""
    if val is None:
        return []
    if isinstance(val, list):
        return val
    val = str(val).strip()
    if not val or val.lower() == "nan":
        return []
    try:
        parsed = ast.literal_eval(val)
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]
    except (ValueError, SyntaxError):
        pass
    return []


def parse_duration_weeks(val):
    """Parses course_time strings like '3 - 6 Months', '1 - 4 Weeks', or a
    single-value form like '2 Months' into an approximate average duration
    in weeks. Returns None if the value is missing or unparseable, so
    callers can distinguish 'unknown duration' from a real zero."""
    if not isinstance(val, str) or not val.strip():
        return None
    text = val.strip().lower()
    match = re.match(r'(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*(week|month)', text)
    single = re.match(r'(\d+(?:\.\d+)?)\s*(week|month)', text) if not match else None

    if match:
        low, high, unit = float(match.group(1)), float(match.group(2)), match.group(3)
    elif single:
        low = high = float(single.group(1))
        unit = single.group(2)
    else:
        return None

    weeks_per_unit = 4.345 if unit.startswith("month") else 1.0
    return round(((low + high) / 2) * weeks_per_unit, 1)


def is_non_english_course(description: str) -> bool:
    """
    Detects whether a course is likely non-English, using its description
    text (NOT the title). Testing found langdetect confidently
    misclassifies short, acronym-heavy titles (e.g. "Understanding Basic
    SQL Syntax" was classified as German at 99.99% confidence) -- this is
    a known weakness with short strings, not a threshold/confidence issue,
    so titles cannot be used reliably. Descriptions are full sentences/
    paragraphs, which langdetect classifies reliably.

    Two signals are combined, since either alone misses real cases seen
    in this dataset:
      1. A raw non-Latin-script character check (catches CJK/Cyrillic
         titles even in truncated/mixed text where langdetect itself
         gets confused, e.g. a title mixing Chinese and English).
      2. langdetect's classification of the description (catches
         Latin-script non-English text, e.g. Spanish, which signal 1
         cannot detect at all since Spanish uses the same script as
         English).

    Returns False (assume English) when detection cannot be determined,
    since it is safer to under-penalize than to wrongly demote a
    genuinely relevant English course.
    """
    combined_text = description or ""
    if not combined_text.strip():
        return False

    non_latin = len(re.findall(r'[^\x00-\x7F\u00C0-\u024F\u1E00-\u1EFF]', combined_text))
    if len(combined_text) > 0 and non_latin / len(combined_text) > 0.15:
        return True

    if not _LANGDETECT_AVAILABLE:
        return False

    try:
        return detect(combined_text) != "en"
    except LangDetectException:
        return False


def embed_texts(texts: list):
    with _model_lock:
        return model.encode(texts, convert_to_tensor=True, show_progress_bar=True)


def process():
    print("Step 1 - Loading skills from role_skills.json...")
    target_skills = load_all_skills_from_role_skills()
    print(f"  Total unique skills found: {len(target_skills)}")

    print("\nStep 2 - Loading Coursera dataset...")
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
        "course_certificate_type":  "cert_type",
        "course_rating":            "rating",
        "course_reviews_num":       "reviews_num_raw",
        "course_difficulty":        "level",
        "course_students_enrolled": "enrolled_raw",
        "course_url":               "url",
        "course_skills":            "skills_raw",
        "course_summary":           "summary_raw",
        "course_description":       "description",
        "course_time":              "duration_raw",
    })

    df["title"]         = df["title"].apply(clean_text)
    df["provider"]      = df["provider"].apply(clean_text)
    df["level"]         = df["level"].apply(clean_text)
    df["enrolled_num"]  = df["enrolled_raw"].apply(parse_count)
    df["reviews_num"]   = df["reviews_num_raw"].apply(parse_count)
    df["skills_list"]   = df["skills_raw"].apply(parse_list_field)
    df["summary_list"]  = df["summary_raw"].apply(parse_list_field)
    # NOTE: a pandas column mixing real floats (e.g. 8.7) with Python None
    # silently upcasts to float64, turning every None into NaN. json.dump()
    # Stored as "object" dtype explicitly so None survives as real None
    # (not NaN) when written to JSON — a float64 column mixing real floats
    # with None silently upcasts None to NaN, which json.dump() writes as
    # a bare, invalid token.
    df["duration_weeks"] = df["duration_raw"].apply(parse_duration_weeks).astype(object)
    df["duration_weeks"] = df["duration_weeks"].where(df["duration_weeks"].notna(), None)

    # Detect likely non-English courses using description text (see
    # is_non_english_course docstring for why title text cannot be used
    # reliably). Used later as a scoring penalty, not a hard exclusion --
    # a non-English course is still better than no course at all for a
    # skill with no other match.
    print("  Detecting course language (using description text)...")
    df["is_non_english"] = df["description"].apply(is_non_english_course)
    non_english_count = df["is_non_english"].sum()
    print(f"  Flagged {non_english_count} of {len(df)} courses as likely non-English")

    # Text used for embedding: title + listed skills, mentioned once (not
    # repeated) — manual precision auditing found repeating the skills
    # list to weight it more heavily actually reduced match precision.
    df["match_text"] = df.apply(
        lambda r: r["title"] + (
            (". Skills: " + ", ".join(r["skills_list"])) if r["skills_list"] else ""
        ),
        axis=1
    )

    df = df.sort_values("enrolled_num", ascending=False).reset_index(drop=True)
    print(f"  Total Coursera courses loaded: {len(df)}")

    print("\nStep 3 - Matching skills to courses (semantic similarity, title + skills)...")
    match_texts = df["match_text"].tolist()
    print(f"  Encoding {len(match_texts)} course title+skills entries...")
    title_embeddings = embed_texts(match_texts)

    skill_names = list(target_skills.keys())
    skill_encode_texts = [expand_for_matching(s) for s in skill_names]
    print(f"  Encoding {len(skill_names)} skill names...")
    skill_embeddings = embed_texts(skill_encode_texts)

    skill_to_courses = {}
    matched_count = 0
    fallback_count = 0

    # Precomputed as a plain list (not repeated df.iloc lookups) since this
    # is read inside an 83-skills x 1000-courses inner loop.
    non_english_flags = df["is_non_english"].tolist()

    # Penalty applied only to ranking/threshold decisions, not to the
    # reported match_score -- match_score should always reflect the TRUE
    # semantic similarity (this matters for the precision evaluation in
    # Chapter 5, Section 5.5, which treats match_score as a pure semantic
    # confidence signal). The penalty exists purely so an English course
    # is preferred over a similarly-scored non-English one, without
    # excluding non-English courses outright when nothing else matches.
    NON_ENGLISH_RANKING_PENALTY = 0.1

    for i, skill in enumerate(skill_names):
        sims = util.cos_sim(skill_embeddings[i], title_embeddings)[0]
        raw_scores = sims.tolist()

        scored = [
            (idx, raw_score, raw_score - (NON_ENGLISH_RANKING_PENALTY if non_english_flags[idx] else 0.0))
            for idx, raw_score in enumerate(raw_scores)
        ]
        scored.sort(key=lambda x: x[2], reverse=True)

        courses = []
        seen_titles = set()
        for idx, raw_score, adjusted_score in scored:
            if adjusted_score < SIMILARITY_THRESHOLD:
                break
            row = df.iloc[idx]
            title = row["title"]
            if title in seen_titles:
                continue
            level = row["level"]
            display_name = f"{title} ({level})" if level and level not in ("", "Mixed") else title
            courses.append({
                "name":           display_name,
                "platform":       "Coursera",
                "provider":       row["provider"],
                "level":          level,
                "rating":         str(row["rating"]),
                "match_score":    round(raw_score, 3),
                "is_non_english": bool(row["is_non_english"]),
                "url":            row["url"] or None,
                "duration_weeks": row["duration_weeks"],
                "skills":         row["skills_list"][:8],
            })
            seen_titles.add(title)
            if len(courses) >= TOP_K_PER_SKILL:
                break

        if courses:
            skill_to_courses[skill] = courses
            matched_count += 1
            top = courses[0]["name"]
            safe = top[:65].encode('ascii', errors='replace').decode('ascii')
            print(f"  [OK] {skill}: {safe}  (score={courses[0]['match_score']}, "
                  f"duration={courses[0]['duration_weeks']}wk)")
        else:
            skill_to_courses[skill] = [{
                "name":           f"Search '{skill}' courses",
                "platform":       "Coursera / Udemy / LinkedIn Learning",
                "provider":       "",
                "level":          "",
                "rating":         "",
                "match_score":    None,
                "url":            None,
                "duration_weeks": None,
                "skills":         [],
            }]
            fallback_count += 1
            print(f"  [--] {skill}: no course above threshold ({SIMILARITY_THRESHOLD}), fallback generated")

    print("\nStep 4 - Saving courses_master.json...")
    with open(SKILLS_PATH, encoding="utf-8") as f:
        roles_data = json.load(f)
    role_names = [r["title"] for r in roles_data.get("roles", [])]

    output = {
        "metadata": {
            "source":         "Coursera Course Dataset (2023 update)",
            "github_source":  "github.com/tianyimasf/tidy-tuesday-social-dataset-analysis",
            "original_dataset": "kaggle.com/datasets/siddharthm1698/coursera-course-dataset",
            "skills_source":  "data/role_skills.json (ONET Jul 2024 - Jun 2025)",
            "roles_covered":  role_names,
            "original_rows":  len(df),
            "total_skills_mapped":      len(skill_to_courses),
            "skills_with_real_courses": matched_count,
            "skills_using_fallback":    fallback_count,
            "platform":       "Coursera",
            "matching_method": (
                "Semantic similarity (all-MiniLM-L6-v2 sentence-transformer cosine "
                f"similarity, threshold={SIMILARITY_THRESHOLD}) between skill name "
                "(acronyms expanded before encoding) and course title combined with "
                "the course's own listed skills (course_skills, mentioned once), "
                "where available. Courses detected as likely non-English (via "
                "langdetect on course_description plus a non-Latin-script character "
                f"check) receive a {NON_ENGLISH_RANKING_PENALTY} ranking penalty so "
                "an English course is preferred when scores are close; this affects "
                "ranking and threshold decisions only, not the reported match_score, "
                "which always reflects true semantic similarity. Real course URLs and "
                "stated duration (course_time, parsed to an average number of weeks) "
                "are included per matched course."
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
        c = skill_to_courses[skill][0]
        safe = c['name'][:55].encode('ascii', errors='replace').decode('ascii')
        print(f"  {skill} -> {safe} | url={bool(c.get('url'))} | duration={c.get('duration_weeks')}wk")


if __name__ == "__main__":
    process()