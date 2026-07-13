# Session Manager — handles anonymous session codes and roadmap persistence
# No personal data stored — users identified only by self-managed session code

import json
import os
import random
import string
from datetime import datetime

ROADMAP_DB_PATH = "data/user_roadmaps.json"


def generate_session_code() -> str:
    letters = ''.join(random.choices(string.ascii_uppercase, k=4))
    numbers = ''.join(random.choices(string.digits, k=4))
    return f"ICT-{numbers}-{letters}"


def load_all_roadmaps() -> dict:
    if not os.path.exists(ROADMAP_DB_PATH):
        return {}
    try:
        with open(ROADMAP_DB_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_all_roadmaps(data: dict):
    with open(ROADMAP_DB_PATH, "w") as f:
        json.dump(data, f, indent=2)


def session_exists(code: str) -> bool:
    all_data = load_all_roadmaps()
    return code in all_data


def save_roadmap_to_session(code: str, profile: dict, roadmap: dict, skill_gap: dict, market_data: dict):
    all_data = load_all_roadmaps()

    phases = []
    for phase in roadmap.get("roadmap", []):
        skills = []
        for skill in phase.get("skills_to_learn", []):
            skills.append({
                "name": skill,
                "status": "not_started"
            })
        phases.append({
            "phase": phase["phase"],
            "phase_name": phase["phase_name"],
            "estimated_weeks": phase.get("estimated_weeks", 8),
            "milestone": phase.get("milestone", ""),
            "resources": phase.get("resources", []),
            "skills": skills,
            "phase_status": "not_started"
        })

    all_data[code] = {
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "profile": {
            "current_role": profile.get("current_role", ""),
            "target_role": profile.get("target_role", ""),
            "experience_years": profile.get("experience_years", 0),
            "current_skills": profile.get("current_skills", [])
        },
        "target_role": profile.get("target_role", ""),
        "gap_percentage": skill_gap.get("gap_percentage", 0),
        "avg_salary_myr": market_data.get("avg_salary_myr", 0),
        "demand_trend": market_data.get("demand_trend", ""),
        "certifications": market_data.get("top_certifications", []),
        "phases": phases,
        "overall_progress": 0
    }

    save_all_roadmaps(all_data)


def load_roadmap_from_session(code: str) -> dict:
    all_data = load_all_roadmaps()
    return all_data.get(code, {})


def update_skill_status(code: str, phase_idx: int, skill_idx: int, new_status: str):
    all_data = load_all_roadmaps()
    if code not in all_data:
        return

    all_data[code]["phases"][phase_idx]["skills"][skill_idx]["status"] = new_status

    for phase in all_data[code]["phases"]:
        skills = phase["skills"]
        if all(s["status"] == "completed" for s in skills):
            phase["phase_status"] = "completed"
        elif any(s["status"] in ["in_progress", "completed"] for s in skills):
            phase["phase_status"] = "in_progress"
        else:
            phase["phase_status"] = "not_started"

    total_skills = sum(
        len(p["skills"]) for p in all_data[code]["phases"]
    )
    completed_skills = sum(
        sum(1 for s in p["skills"] if s["status"] == "completed")
        for p in all_data[code]["phases"]
    )
    all_data[code]["overall_progress"] = (
        round((completed_skills / total_skills) * 100)
        if total_skills > 0 else 0
    )

    save_all_roadmaps(all_data)


def delete_session(code: str):
    all_data = load_all_roadmaps()
    if code in all_data:
        del all_data[code]
        save_all_roadmaps(all_data)