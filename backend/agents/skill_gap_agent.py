import json
import sys
import os
import threading
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sentence_transformers import SentenceTransformer, util

model = SentenceTransformer("all-MiniLM-L6-v2")
SIMILARITY_THRESHOLD = 0.75

_model_lock = threading.Lock()

# FIX: the semantic similarity model doesn't reliably score short acronyms
# as similar enough to their spelled-out form to clear SIMILARITY_THRESHOLD
# — e.g. "NLP" vs "Natural Language Processing" scores below 0.75 despite
# being the exact same skill, since a 3-letter acronym embeds with much
# less surrounding context than its full name does. A user who typed "NLP"
# was therefore shown a false skill gap for a skill they actually have,
# and the roadmap tried to schedule it again as something to learn.
# A small, fixed list of common ICT acronyms is checked for an exact
# match (after expanding both sides to the same form) BEFORE the fuzzy
# embedding comparison runs, so these known-equivalent pairs are never
# left to the model's similarity score alone.
ACRONYM_EXPANSIONS = {
    "nlp":    "natural language processing",
    "ml":     "machine learning",
    "ai":     "artificial intelligence",
    "cv":     "computer vision",
    "llm":    "large language model",
    "llms":   "large language models",
    "iot":    "internet of things",
    "ui":     "user interface",
    "ux":     "user experience",
    "api":    "application programming interface",
    "os":     "operating system",
    "siem":   "security information and event management",
    "soc":    "security operations center",
    "ci/cd":  "continuous integration and continuous deployment",
    "devops": "development and operations",
    "ar":     "augmented reality",
    "vr":     "virtual reality",
    "etl":    "extract transform load",
    "crm":    "customer relationship management",
    "saas":   "software as a service",
    "paas":   "platform as a service",
    "iaas":   "infrastructure as a service",
    "qa":     "quality assurance",
}


def _normalize_skill_text(s: str) -> str:
    s = s.strip().lower()
    return ACRONYM_EXPANSIONS.get(s, s)


def warm_embedding_cache(texts, cache: dict):
    to_encode = [t for t in texts if t not in cache]
    if not to_encode:
        return
    with _model_lock:
        embeddings = model.encode(to_encode, convert_to_tensor=True)
    for text, emb in zip(to_encode, embeddings):
        cache[text] = emb


def semantic_skill_match(user_skill: str, required_skill: str, cache: dict = None) -> bool:
    u, r = user_skill.lower(), required_skill.lower()

    # Acronym check first: guaranteed match for known ICT abbreviations
    # regardless of what the embedding similarity score happens to be.
    if _normalize_skill_text(u) == _normalize_skill_text(r):
        return True

    if cache is None:
        # Fallback path — preserves the exact original behaviour for any
        # external caller that doesn't pass a cache.
        with _model_lock:
            embeddings = model.encode([u, r], convert_to_tensor=True)
        similarity = util.cos_sim(embeddings[0], embeddings[1]).item()
        return similarity >= SIMILARITY_THRESHOLD

    warm_embedding_cache([u, r], cache)
    similarity = util.cos_sim(cache[u], cache[r]).item()
    return similarity >= SIMILARITY_THRESHOLD


def compute_skill_gap_core(current_skills: list, required: list, advanced: list,
                           skill_frequency: dict = None, embedding_cache: dict = None) -> dict:
    """
    The actual gap-matching logic, decoupled from role_skills.json lookups.
    Works against ANY required/advanced skill lists — used both for the
    canonical 8-role lookup (run_skill_gap_agent below) AND for computing a
    gap against a SPECIFIC job posting's own required_skills/preferred_skills
    (used when a user sets a specific job as their target, so the gap
    reflects what that job actually asks for rather than the generic role
    category average).
    """
    if embedding_cache is None:
        embedding_cache = {}
    skill_frequency = skill_frequency or {}

    all_texts = (
        {s.lower() for s in current_skills} |
        {s.lower() for s in required} |
        {s.lower() for s in advanced}
    )
    warm_embedding_cache(all_texts, embedding_cache)

    matched = []
    missing_required = []
    missing_advanced = []

    for req_skill in required:
        skill_matched = False
        for user_skill in current_skills:
            if semantic_skill_match(user_skill, req_skill, embedding_cache):
                skill_matched = True
                break
        if skill_matched:
            matched.append(req_skill)
        else:
            missing_required.append(req_skill)

    matched_advanced = []
    for adv_skill in advanced:
        skill_matched = False
        for user_skill in current_skills:
            if semantic_skill_match(user_skill, adv_skill, embedding_cache):
                skill_matched = True
                break
        if skill_matched:
            matched_advanced.append(adv_skill)
        else:
            missing_advanced.append(adv_skill)

    def get_frequency(skill):
        for key, val in skill_frequency.items():
            if key.lower() == skill.lower():
                return val
        return 0

    missing_required_sorted = sorted(
        missing_required, key=lambda s: get_frequency(s), reverse=True
    )
    missing_advanced_sorted = sorted(
        missing_advanced, key=lambda s: get_frequency(s), reverse=True
    )

    total_skills = len(required) + len(advanced)
    matched_count = len(matched) + len(matched_advanced)
    gap_percentage = round(
        (1 - matched_count / total_skills) * 100
    ) if total_skills > 0 else 0

    missing_with_frequency = [
        {
            "skill": skill,
            "frequency": get_frequency(skill),
            "priority": "high" if get_frequency(skill) >= 70
                        else "medium" if get_frequency(skill) >= 40
                        else "low"
        }
        for skill in missing_required_sorted
    ]

    return {
        "matched_skills": matched + matched_advanced,
        "matched_required_skills": matched,
        "matched_advanced_skills": matched_advanced,
        "missing_required_skills": missing_required_sorted,
        "missing_required_with_priority": missing_with_frequency,
        "missing_advanced_skills": missing_advanced_sorted,
        "gap_percentage": gap_percentage,
    }


def run_skill_gap_agent(profile: dict, roles_data: dict, embedding_cache: dict = None) -> dict:
    if embedding_cache is None:
        embedding_cache = {}

    target_role = profile.get("target_role", "")
    current_skills = profile.get("current_skills", [])

    role_info = None
    for role in roles_data["roles"]:
        if role["title"].lower() == target_role.lower():
            role_info = role
            break

    if not role_info:
        return {
            "error": f"Role '{target_role}' not found in knowledge base",
            "matched_skills": [],
            "missing_required_skills": [],
            "missing_advanced_skills": [],
            "gap_percentage": 100
        }

    required = role_info["required_skills"]
    advanced = role_info["advanced_skills"]
    skill_frequency = role_info.get("skill_frequency", {})

    core = compute_skill_gap_core(current_skills, required, advanced, skill_frequency, embedding_cache)

    return {
        "target_role": target_role,
        **core,
        "avg_salary_myr": role_info["avg_salary_myr"],
        "demand_trend": role_info["demand_trend"],
        "certifications": role_info["certifications"],
        "core_tasks": role_info.get("core_tasks", [])
    }


if __name__ == "__main__":
    with open("data/role_skills.json") as f:
        roles_data = json.load(f)

    test_profile = {
        "current_role": "Student",
        "current_skills": ["Python", "SQL", "Excel"],
        "target_role": "Data Analyst",
        "experience_years": 0
    }

    print("Running Skill Gap Agent with frequency-sorted output...")
    result = run_skill_gap_agent(test_profile, roles_data)
    print(json.dumps(result, indent=2))