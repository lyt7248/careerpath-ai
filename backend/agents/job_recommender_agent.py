# Job Recommender Agent
# Matches user profile to real ICT job postings from JobStreet Malaysia
# Dataset: azrai99/job-dataset (HuggingFace, CC BY 4.0)
#
# PERFORMANCE FIX: the original calculate_skill_match() called model.encode()
# fresh for every (user_skill, job_skill) pair, for every job — re-encoding
# the same skill strings hundreds/thousands of times per request. This
# version encodes each unique skill string exactly once per request (batched),
# caches it, and reuses it for every comparison. The matching LOGIC and
# thresholds (exact match, then cosine similarity >= 0.75) are unchanged —
# only how the embeddings are computed.

import json
import os
import re
import sys
import threading

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sentence_transformers import SentenceTransformer, util

# CONCURRENCY FIX (same root cause as skill_gap_agent.py): the underlying
# Rust tokenizer inside SentenceTransformer is not safe to call from two
# threads at the same instant — doing so raises "RuntimeError: Already
# borrowed". FastAPI runs each (non-async) route in its own thread, and
# React 18 StrictMode double-fires useEffect in dev mode, so two encode()
# calls can genuinely land at the same moment (e.g. two overlapping Job
# Matches requests, or a Job Matches request overlapping a Compare Roles
# request that also calls into a SentenceTransformer instance). This lock
# serialises every encode() call in this module so the tokenizer is never
# entered concurrently, regardless of which caller triggered it.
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


def get_user_level(experience_years: int) -> str:
    if experience_years == 0:
        return "entry"
    elif experience_years <= 2:
        return "junior"
    elif experience_years <= 5:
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

    user_level        = get_user_level(experience)
    compatible_levels = LEVEL_COMPATIBILITY.get(user_level, ["entry","junior"])
    excluded_words    = SENIORITY_EXCLUSIONS.get(user_level, [])

    # Filter by role category
    role_jobs = [
        j for j in jobs
        if j.get("role_category", "").lower() == target_role.lower()
    ]
    if not role_jobs:
        role_jobs = jobs[:100]

    # Filter by seniority and minimum skill count
    filtered_jobs = []
    for job in role_jobs:
        if len(job.get("required_skills", [])) < 2:
            continue
        title_lower = job["title"].lower()
        if any(w in title_lower for w in excluded_words):
            continue
        job_level    = job.get("experience_level", "entry")
        job_seniority = job.get("seniority", "junior")
        if (job_level not in compatible_levels and
                job_seniority not in compatible_levels):
            continue
        filtered_jobs.append(job)

    if not filtered_jobs:
        filtered_jobs = role_jobs[:20]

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
            # Exposed so the frontend can use the canonical role category
            # (one of the 8 roles the AI agents understand) when a user picks
            # "Set as Target" — the specific posting title (e.g. "Information
            # Security Executive") isn't something skill_gap_agent/
            # roadmap_agent know how to compute against directly.
            "role_category":       job.get("role_category", target_role),
            "employment_type":     job.get("employment_type", "Full time"),
            "experience_required": job.get("experience_required",
                                           "Not specified"),
            "experience_level":    job.get("experience_level", "entry"),
            "salary_min":          job.get("salary_min"),
            "salary_max":          job.get("salary_max"),
            "required_skills":     required,
            "preferred_skills":    job.get("preferred_skills", []),
            "description":         clean_display_text(
                                       job.get("description", ""), 500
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
            "description":         clean_display_text(job.get("description", ""), 500),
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