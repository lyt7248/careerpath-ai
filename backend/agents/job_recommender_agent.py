# Job Recommender Agent
# Matches user profile to real ICT job postings from JobStreet Malaysia
# Dataset: azrai99/job-dataset (HuggingFace, CC BY 4.0)
#
# Each unique skill string is embedded once per request and cached, then
# reused for every comparison (exact match, else cosine similarity >= 0.75).

import json
import os
import re
import sys
import threading

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sentence_transformers import SentenceTransformer, util

# Serialises every encode() call in this module — SentenceTransformer's
# tokenizer isn't safe to call from two threads at once.
_model_lock = threading.Lock()

SOFT_SKILLS_EXCLUDE = {
    "communication", "teamwork", "problem solving", "networking basics",
    "microsoft office", "analytical thinking", "critical thinking",
    "presentation skills", "written communication", "verbal communication",
    "collaboration", "leadership", "time management", "attention to detail",
    "interpersonal skills", "organisational skills", "adaptability"
}

model     = SentenceTransformer("all-MiniLM-L6-v2")
JOBS_PATH = "data/ict_jobs.json"


def clean_display_text(text: str, max_len: int = 500) -> str:
    """Strip encoding artifacts (乱码) from job descriptions."""
    if not isinstance(text, str):
        return ""
    # Remove all non-printable and non-ASCII characters
    text = re.sub(r'[^\x20-\x7E\n]', ' ', text)
    # Collapse multiple spaces/newlines
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n{2,}', '\n', text)
    text = text.strip()
    return text[:max_len] if max_len else text


def load_jobs() -> list:
    if not os.path.exists(JOBS_PATH):
        return []
    with open(JOBS_PATH, encoding="utf-8") as f:
        data = json.load(f)
    return data.get("jobs", [])


def warm_embedding_cache(texts: set, cache: dict):
    """Batch-encode every string not already in the cache, in a single call."""
    to_encode = [t for t in texts if t not in cache]
    if not to_encode:
        return
    with _model_lock:
        embeddings = model.encode(to_encode, convert_to_tensor=True)
    for text, emb in zip(to_encode, embeddings):
        cache[text] = emb


def calculate_skill_match(user_skills: list, job_skills: list, embedding_cache: dict) -> dict:
    technical_skills = [
        s for s in job_skills
        if s.lower() not in SOFT_SKILLS_EXCLUDE
    ] or job_skills

    user_skills_lower = [s.lower() for s in user_skills]
    job_skills_lower   = [s.lower() for s in technical_skills]

    # Make sure every skill string involved already has a cached embedding.
    # In practice, for a whole request this ends up being a no-op after the
    # first job, since the same user skills + a largely overlapping pool of
    # job skills repeat across postings.
    warm_embedding_cache(set(user_skills_lower) | set(job_skills_lower), embedding_cache)

    matched = []
    missing = []

    for job_skill, job_skill_lower in zip(technical_skills, job_skills_lower):
        if job_skill_lower in user_skills_lower:
            matched.append(job_skill)
            continue

        found = False
        job_emb = embedding_cache.get(job_skill_lower)
        if job_emb is not None:
            for user_skill_lower in user_skills_lower:
                user_emb = embedding_cache.get(user_skill_lower)
                if user_emb is None:
                    continue
                try:
                    sim = util.cos_sim(user_emb, job_emb).item()
                    if sim >= 0.75:
                        found = True
                        break
                except Exception:
                    pass

        if found:
            matched.append(job_skill)
        else:
            missing.append(job_skill)

    total     = len(technical_skills)
    match_pct = round((len(matched) / total) * 100) if total > 0 else 0

    return {
        "matched":          matched,
        "missing":          missing,
        "match_percentage": match_pct
    }


def compute_effective_experience_years(experience_years: int, background_relevance: str) -> int:
    """
    Scales raw work experience down based on how relevant it is to the
    target role, so seniority bucketing reflects effective (not raw) years.
    """
    if background_relevance == "low":
        # Little overlap with the target role: doesn't count toward seniority.
        return 0
    elif background_relevance == "medium":
        # Partial overlap: count roughly half the raw years.
        return experience_years // 2
    else:
        # "high" (or unrecognised): background is closely aligned, use raw years.
        return experience_years


def get_user_level(experience_years: int, background_relevance: str = "high") -> str:
    """
    Buckets a user into entry/junior/mid/senior based on effective (not
    raw) experience years, so a career pivoter with unrelated background
    isn't shown senior-level job postings they aren't actually ready for.
    """
    effective_years = compute_effective_experience_years(experience_years, background_relevance)

    if effective_years == 0:
        return "entry"
    elif effective_years <= 2:
        return "junior"
    elif effective_years <= 5:
        return "mid"
    else:
        return "senior"


LEVEL_COMPATIBILITY = {
    "entry":  ["entry", "junior"],
    "junior": ["entry", "junior", "mid"],
    "mid":    ["junior", "mid", "senior"],
    "senior": ["mid", "senior"]
}

SENIORITY_EXCLUSIONS = {
    "entry":  ["senior", "lead", "head", "director",
               "vp", "chief", "principal"],
    "junior": ["director", "vp", "chief"],
    "mid":    [],
    "senior": []
}


def run_job_recommender_agent(profile: dict, top_n: int = 5) -> list:
    jobs        = load_jobs()
    target_role = profile.get("target_role", "")
    user_skills = profile.get("current_skills", [])
    experience  = profile.get("experience_years", 0)
    background_relevance = profile.get("background_relevance", "high")

    user_level        = get_user_level(experience, background_relevance)
    compatible_levels = LEVEL_COMPATIBILITY.get(user_level, ["entry","junior"])
    excluded_words    = SENIORITY_EXCLUSIONS.get(user_level, [])

    # Log both raw and effective years so it's clear which one drove the result.
    effective_experience = compute_effective_experience_years(experience, background_relevance)
    print(f"[JobRecommender] background_relevance={background_relevance!r}, "
          f"raw_years={experience} -> effective_years={effective_experience} "
          f"-> user_level={user_level!r} -- showing job seniorities: {compatible_levels}")

    # Filter by role category
    role_jobs = [
        j for j in jobs
        if j.get("role_category", "").lower() == target_role.lower()
    ]
    used_category_fallback = not role_jobs
    if not role_jobs:
        role_jobs = jobs[:100]

    # Filter by seniority and minimum skill count.
    # Itemized counters below make it clear from the logs WHY a job was
    # excluded (too few skills, seniority keyword, or level mismatch), or
    # whether the role_jobs[:20] fallback kicked in.
    filtered_jobs = []
    excluded_too_few_skills = 0
    excluded_title_keyword  = 0
    excluded_seniority      = 0

    for job in role_jobs:
        if len(job.get("required_skills", [])) < 2:
            excluded_too_few_skills += 1
            continue
        title_lower = job["title"].lower()
        if any(w in title_lower for w in excluded_words):
            excluded_title_keyword += 1
            continue
        job_level    = job.get("experience_level", "entry")
        job_seniority = job.get("seniority", "junior")
        if (job_level not in compatible_levels and
                job_seniority not in compatible_levels):
            excluded_seniority += 1
            continue
        filtered_jobs.append(job)

    used_filtered_fallback = not filtered_jobs
    if not filtered_jobs:
        filtered_jobs = role_jobs[:20]

    print(f"[JobRecommender] Filtering breakdown for target_role={target_role!r}, "
          f"user_level={user_level!r}, compatible_levels={compatible_levels}, "
          f"excluded_words={excluded_words}:")
    print(f"  role_jobs matching category: {len(role_jobs)}"
          f"{' (category fallback used: no jobs matched this category at all)' if used_category_fallback else ''}")
    print(f"  excluded — too few listed skills (<2): {excluded_too_few_skills}")
    print(f"  excluded — title contains a seniority-exclusion word: {excluded_title_keyword}")
    print(f"  excluded — experience_level/seniority field mismatch: {excluded_seniority}")
    print(f"  passed all filters: {len(filtered_jobs) if not used_filtered_fallback else 0}")
    if used_filtered_fallback:
        print(f"  -> NOTHING passed all filters -- fell back to the first "
              f"{len(filtered_jobs)} role_jobs regardless of seniority match")
    else:
        print(f"  final filtered_jobs count: {len(filtered_jobs)}")

    # One embedding cache, shared across every job scored in this request —
    # this is what eliminates the redundant re-encoding.
    embedding_cache = {}

    # Pre-warm the cache for all user skills once, up front (also batched).
    warm_embedding_cache({s.lower() for s in user_skills}, embedding_cache)

    # Score each job
    scored_jobs = []
    for job in filtered_jobs:
        required = job.get("required_skills", [])
        if not required:
            continue

        match_result = calculate_skill_match(user_skills, required, embedding_cache)

        scored_jobs.append({
            "job_id":              job["job_id"],
            "title":               job["title"],
            "company":             job["company"],
            "location":            job["location"],
            # Canonical role category (one of the 8 roles the agents
            # understand), used when the user picks "Set as Target".
            "role_category":       job.get("role_category", target_role),
            "employment_type":     job.get("employment_type", "Full time"),
            "experience_required": job.get("experience_required",
                                           "Not specified"),
            "experience_level":    job.get("experience_level", "entry"),
            "salary_min":          job.get("salary_min"),
            "salary_max":          job.get("salary_max"),
            "required_skills":     required,
            "preferred_skills":    job.get("preferred_skills", []),
            # max_len=None keeps the encoding cleanup but sends the full
            # text, leaving display truncation to the frontend.
            "description":         clean_display_text(
                                       job.get("description", ""), max_len=None
                                   ),
            "source":              job.get("source", "JobStreet Malaysia"),
            "match_percentage":    match_result["match_percentage"],
            "matched_skills":      match_result["matched"],
            "missing_skills":      match_result["missing"]
        })

    scored_jobs.sort(key=lambda x: x["match_percentage"], reverse=True)
    return scored_jobs[:top_n]


def search_jobs(profile: dict, query: str, limit: int = 30) -> list:
    """
    Searches the FULL job dataset by keyword (title/company/role category) —
    unlike run_job_recommender_agent, this is NOT restricted to the user's
    current target_role. This is what powers "search for related jobs"
    beyond the auto-matched list, e.g. someone targeting Cybersecurity
    Analyst who wants to see what's out there for "SOC Analyst" or a
    specific company name.
    """
    jobs = load_jobs()
    user_skills = profile.get("current_skills", [])
    q = (query or "").strip().lower()

    if not q:
        return []

    matches = [
        j for j in jobs
        if q in j.get("title", "").lower()
        or q in j.get("company", "").lower()
        or q in j.get("role_category", "").lower()
    ]

    embedding_cache = {}
    warm_embedding_cache({s.lower() for s in user_skills}, embedding_cache)

    scored = []
    for job in matches:
        required = job.get("required_skills", [])
        if not required:
            continue
        match_result = calculate_skill_match(user_skills, required, embedding_cache)
        scored.append({
            "job_id":              job["job_id"],
            "title":               job["title"],
            "company":             job["company"],
            "location":            job["location"],
            "role_category":       job.get("role_category", ""),
            "employment_type":     job.get("employment_type", "Full time"),
            "experience_required": job.get("experience_required", "Not specified"),
            "experience_level":    job.get("experience_level", "entry"),
            "salary_min":          job.get("salary_min"),
            "salary_max":          job.get("salary_max"),
            "required_skills":     required,
            "preferred_skills":    job.get("preferred_skills", []),
            "description":         clean_display_text(job.get("description", ""), max_len=None),
            "source":              job.get("source", "JobStreet Malaysia"),
            "match_percentage":    match_result["match_percentage"],
            "matched_skills":      match_result["matched"],
            "missing_skills":      match_result["missing"]
        })

    scored.sort(key=lambda x: x["match_percentage"], reverse=True)
    return scored[:limit]


if __name__ == "__main__":
    test_profile = {
        "current_role":   "Computer Science Student",
        "current_skills": ["Python", "SQL", "Excel"],
        "target_role":    "Data Analyst",
        "experience_years": 0
    }
    print("Running Job Recommender Agent...")
    results = run_job_recommender_agent(test_profile)
    if not results:
        print("No jobs found.")
    else:
        for job in results:
            salary = (
                f"MYR {job['salary_min']:,} – {job['salary_max']:,}"
                if job["salary_min"] and job["salary_max"]
                else "Not disclosed"
            )
            print(f"\n{job['title']} at {job['company']}")
            print(f"  Match:   {job['match_percentage']}%")
            print(f"  Salary:  {salary}")
            print(f"  Matched: {job['matched_skills']}")
            print(f"  Missing: {job['missing_skills']}")
            print(f"  Desc:    {job['description'][:80]}...")