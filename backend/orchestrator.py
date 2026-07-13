import sys
import os
import json

BACKEND = os.path.dirname(os.path.abspath(__file__))
ROOT    = os.path.dirname(BACKEND)
sys.path.insert(0, BACKEND)
sys.path.insert(0, ROOT)

from agents.profile_agent       import run_profile_agent, extract_held_items_from_goals
from agents.skill_gap_agent     import run_skill_gap_agent
from agents.market_agent        import run_market_agent
from agents.roadmap_agent       import run_roadmap_agent
from agents.explainability_agent import run_explainability_agent
from agents.job_recommender_agent import run_job_recommender_agent


def run_orchestrator(user_input: str, goals: str = "") -> dict:
    print("\n[Orchestrator] Starting career guidance pipeline...")

    print("[Agent 1/5] Running Profile Agent...")
    profile = run_profile_agent(user_input)
    print(f"  -> Identified role: {profile.get('target_role')}")
    print(f"  -> Current skills: {profile.get('current_skills')}")

    # Inject the user's literal stated goals directly into the profile dict,
    # rather than relying on the Profile Agent's GPT call to re-extract it
    # from the free-text input sentence (its extraction schema doesn't
    # capture a "goals" field at all, so it was previously silently dropped).
    # This also means goals now get persisted as part of profile_json when
    # the roadmap is saved, so they can be reloaded/pre-filled later.
    profile["goals"] = goals

    # The goals text can mention skills/certifications the person already
    # holds (e.g. "I already have CompTIA Security+") — the main extraction
    # above never sees this text at all, so without this, stating "I already
    # have X" in your goals had zero effect anywhere in the system. This is
    # additive only and deliberately conservative (see
    # extract_held_items_from_goals's docstring) — it never removes anything,
    # only adds genuinely-already-held items the main extraction missed.
    if goals:
        held = extract_held_items_from_goals(goals)
        if held["skills"]:
            existing_lc = {s.lower() for s in profile.get("current_skills", [])}
            new_skills = [s for s in held["skills"] if s.lower() not in existing_lc]
            if new_skills:
                profile["current_skills"] = profile.get("current_skills", []) + new_skills
                print(f"  -> Also recognised from goals text as already held: {new_skills}")
        if held["certifications"]:
            existing_certs_lc = {c.lower() for c in profile.get("certifications", [])}
            new_certs = [c for c in held["certifications"] if c.lower() not in existing_certs_lc]
            if new_certs:
                profile["certifications"] = profile.get("certifications", []) + new_certs
                print(f"  -> Also recognised certifications already held from goals text: {new_certs}")

    with open("data/role_skills.json") as f:
        roles_data = json.load(f)

    print("[Agent 2/5] Running Skill Gap Agent...")
    skill_gap = run_skill_gap_agent(profile, roles_data)
    print(f"  -> Gap percentage: {skill_gap.get('gap_percentage')}%")
    print(f"  -> Missing required: {skill_gap.get('missing_required_skills')}")

    print("[Agent 3/5] Running Market Intelligence Agent...")
    market_data = run_market_agent(profile.get("target_role", ""), roles_data)
    print(f"  -> Demand trend: {market_data.get('demand_trend')}")
    print(f"  -> Average salary: MYR {market_data.get('avg_salary_myr')}")

    print("[Agent 4/5] Running Roadmap Agent...")
    roadmap = run_roadmap_agent(profile, skill_gap, market_data)
    print(f"  -> Generated {len(roadmap.get('roadmap', []))} phases")

    print("[Agent 5/5] Running Explainability Agent...")
    explanation = run_explainability_agent(profile, skill_gap, market_data, roadmap)
    print(f"  -> Explanation generated")

    print("[Orchestrator] Pipeline complete.\n")

    return {
        "profile": profile,
        "skill_gap": skill_gap,
        "market_data": market_data,
        "roadmap": roadmap,
        "explanation": explanation
    }


if __name__ == "__main__":
    user_input = """
    I am a final year Computer Science student. I know Python, SQL, and Excel.
    I want to become a Data Analyst.
    """

    result = run_orchestrator(user_input)

    print("=" * 50)
    print("FINAL OUTPUT")
    print("=" * 50)
    print(json.dumps(result, indent=2))