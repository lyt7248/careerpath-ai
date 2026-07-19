"""
test_roadmap_pacing.py

Tests two specific claims about the pacing logic in roadmap_agent.py:

1. WITH a stated time constraint (e.g. "within 6 months"): the three
   background_relevance tiers (high/medium/low) should produce genuinely
   DIFFERENT phase pacing from GPT itself, since each tier is now given
   an explicit effective_experience_years number to reason from.

2. WITHOUT a stated time constraint: the real course-duration floor
   should apply THE SAME WAY regardless of background_relevance, since
   it is derived purely from real course data (identical matched courses
   across all three tiers, because skill_gap/market_data are held
   constant) -- not discounted or inflated by relevance tier.

Holds current_skills, target_role, and skill_gap CONSTANT across all six
runs so the only variable is background_relevance and whether a time
constraint is stated -- otherwise a difference in pacing could just be
GPT's normal run-to-run variance, not a real effect of the variable being
tested.

Usage:
    python test_roadmap_pacing.py
"""

from agents.roadmap_agent import run_roadmap_agent

# Held constant across every run
BASE_PROFILE = {
    "current_role": "Software Developer",
    "current_skills": ["Python", "SQL", "Excel"],
    "target_role": "Data Analyst",
    "experience_years": 6,
    "certifications": [],
    "education": "Bachelor of Computer Science",
}

SKILL_GAP = {
    "target_role": "Data Analyst",
    "matched_skills": ["Python", "SQL", "Excel"],
    "missing_required_skills": ["Microsoft Power BI", "Tableau", "Statistics"],
    "missing_required_with_priority": [
        {"skill": "Microsoft Power BI", "frequency": 54, "priority": "medium"},
        {"skill": "Tableau", "frequency": 54, "priority": "medium"},
        {"skill": "Statistics", "frequency": 30, "priority": "low"},
    ],
    "missing_advanced_skills": ["R", "Machine Learning basics", "Apache Spark"],
    "gap_percentage": 75,
}

MARKET_DATA = {
    "target_role": "Data Analyst",
    "demand_trend": "growing",
    "demand_summary": "Growing demand for Data Analysts in Malaysia.",
    "avg_salary_myr": 6025,
    "entry_level_years": 0,
    "related_roles": ["Data Scientist", "Business Analyst"],
    "top_certifications": ["Google Data Analytics", "Microsoft PL-300"],
    "soft_skills_needed": ["Critical Thinking", "Communication"],
    "core_tasks": ["Analyse data", "Create dashboards"],
    "rag_context": "Role: Data Analyst\nRequired skills: SQL, Python, Power BI",
}


def total_technical_weeks(roadmap_result):
    """Sum estimated_weeks across the technical phases (phase < 3)."""
    total = 0
    for phase in roadmap_result.get("roadmap", []):
        if phase.get("phase", 0) < 3:
            total += phase.get("estimated_weeks", 0) or 0
    return total


def run_one(background_relevance, goals_text):
    profile = {**BASE_PROFILE, "background_relevance": background_relevance, "goals": goals_text}
    result = run_roadmap_agent(profile, SKILL_GAP, MARKET_DATA)
    return total_technical_weeks(result), result


def main():
    print("=" * 70)
    print("TEST 1: WITH stated time constraint ('within 6 months')")
    print("Expectation: the three tiers should show DIFFERENT totals")
    print("=" * 70)
    goals_with_constraint = "I want to become a Data Analyst within 6 months"
    with_constraint_results = {}
    for tier in ["high", "medium", "low"]:
        total, _ = run_one(tier, goals_with_constraint)
        with_constraint_results[tier] = total
        print(f"  background_relevance={tier:6s} -> total technical weeks: {total}")

    distinct = len(set(with_constraint_results.values()))
    print(f"\n  Distinct values across 3 tiers: {distinct} (want 3, or at least 2)")
    if distinct == 1:
        print("  FAIL: all three tiers produced the IDENTICAL total -- GPT is not "
              "differentiating pacing by background_relevance despite the "
              "explicit effective_experience_years signal.")
    else:
        print("  Some differentiation observed across tiers.")

    print()
    print("=" * 70)
    print("TEST 2: WITHOUT a stated time constraint")
    print("Expectation: the real-course-duration floor should apply THE SAME "
          "WAY regardless of tier (same matched courses = same real duration "
          "data, not discounted by relevance)")
    print("=" * 70)
    goals_no_constraint = "I want to become a Data Analyst"
    without_constraint_results = {}
    for tier in ["high", "medium", "low"]:
        total, result = run_one(tier, goals_no_constraint)
        without_constraint_results[tier] = total
        print(f"  background_relevance={tier:6s} -> total technical weeks: {total}")

    floor_values = set(without_constraint_results.values())
    print(f"\n  Distinct floor-applied totals across 3 tiers: {len(floor_values)}")
    if len(floor_values) == 1:
        print("  PASS: the floor produced the SAME total regardless of "
              "background_relevance, as intended -- real course duration "
              "is not being discounted by relevance tier.")
    else:
        print("  NOTE: totals differ across tiers even without a time "
              "constraint. This could mean GPT's OWN estimate (before the "
              "floor check) already exceeded the real-duration floor "
              "differently per tier, which is fine -- check the console "
              "output from roadmap_agent.py itself (the '[Roadmap] ... "
              "raising to match real data' print lines) to see whether the "
              "FLOOR value it computed was identical across tiers, even if "
              "the FINAL total differs because GPT's own starting estimate "
              "differed per tier.")


if __name__ == "__main__":
    main()