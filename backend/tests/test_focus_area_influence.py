"""
test_focus_area_influence.py

This test checks whether the REORDERING mechanism itself works — it uses
an EXACT skill name in the goals text ("Cloud Security", "Threat
Intelligence"), which scores highest under roadmap_agent.py's semantic
(embedding-based) focus-area matching (FOCUS_AREA_SIMILARITY_THRESHOLD),
so it's unaffected by whether the match is exact or a paraphrase. It does
NOT test recognising a stated focus that's a paraphrase rather than an
exact skill name — that capability is tested separately in
test_focus_area_semantic.py.

Tests whether roadmap_agent.py's "focus area" prompt instruction --
"if the stated goals mention a specific focus area... let that influence
which skills or certifications are emphasised" -- actually does anything.

Methodology: holds current_skills, target_role, and the ENTIRE skill gap
identical across three runs, varying ONLY the goals text. Uses a skill
gap containing multiple missing skills of similar priority/frequency, so
frequency-based phase ordering (the prompt's OTHER, separate rule: "Phase
1: highest frequency missing REQUIRED skills first") doesn't already
determine the answer on its own -- if "focus area" has any real effect,
it should be visible as the stated-focus skill moving earlier in phase
assignment specifically BECAUSE of the focus statement, not because it
already had the highest frequency regardless.

Run A: no goals text at all (baseline)
Run B: goals mention focusing on "Cloud Security" specifically
Run C: goals mention focusing on "Threat Intelligence" instead

If the instruction works, Cloud Security should appear earlier (or in an
earlier phase) in Run B than in Run A/C, and Threat Intelligence should
show the same pattern in Run C specifically -- i.e. whichever skill is
named as the focus should visibly move, not just one skill always winning
regardless of what's stated.

Usage:
    python test_focus_area_influence.py
"""

from agents.roadmap_agent import run_roadmap_agent

BASE_PROFILE = {
    "current_role": "IT Support Technician",
    "current_skills": ["Networking basics", "Windows Server"],
    "target_role": "Cybersecurity Analyst",
    "experience_years": 2,
    "background_relevance": "medium",
    "certifications": [],
    "education": "Bachelor of Computer Science",
}

# Deliberately similar-priority missing skills, so frequency-based ordering
# alone shouldn't obviously determine phase placement -- if it did, the
# focus-area test would be meaningless, since we couldn't tell whether a
# skill's position came from its stated focus or just its frequency rank.
SKILL_GAP = {
    "target_role": "Cybersecurity Analyst",
    "matched_skills": ["Networking basics", "Windows Server"],
    "missing_required_skills": ["SIEM tools", "Firewalls", "Risk Assessment"],
    "missing_required_with_priority": [
        {"skill": "SIEM tools", "frequency": 45, "priority": "medium"},
        {"skill": "Firewalls", "frequency": 44, "priority": "medium"},
        {"skill": "Risk Assessment", "frequency": 43, "priority": "medium"},
    ],
    "missing_advanced_skills": ["Cloud Security", "Threat Intelligence", "SOC operations", "Network automation"],
    "gap_percentage": 70,
}

MARKET_DATA = {
    "target_role": "Cybersecurity Analyst",
    "demand_trend": "growing",
    "demand_summary": "Growing demand for Cybersecurity Analysts in Malaysia.",
    "avg_salary_myr": 6500,
    "entry_level_years": 1,
    "related_roles": ["SOC Analyst", "Security Engineer"],
    "top_certifications": ["CompTIA Security+", "CEH"],
    "soft_skills_needed": ["Critical Thinking", "Communication"],
    "core_tasks": ["Monitor security alerts", "Assess vulnerabilities"],
    "rag_context": "Role: Cybersecurity Analyst\nRequired skills: SIEM tools, Firewalls, Risk Assessment",
}


def phase_position(roadmap_result, skill_name):
    """Returns (phase_number, index_within_phase) for a skill, or None if absent."""
    for phase in roadmap_result.get("roadmap", []):
        skills = phase.get("skills_to_learn", [])
        for idx, s in enumerate(skills):
            if s.lower() == skill_name.lower():
                return (phase.get("phase"), idx)
    return None


def run_one(goals_text, label):
    profile = {**BASE_PROFILE, "goals": goals_text}
    result = run_roadmap_agent(profile, SKILL_GAP, MARKET_DATA)
    cloud_pos = phase_position(result, "Cloud Security")
    threat_pos = phase_position(result, "Threat Intelligence")
    print(f"\n=== {label} ===")
    print(f"  goals: {goals_text!r}")
    print(f"  Cloud Security position:      {cloud_pos}")
    print(f"  Threat Intelligence position: {threat_pos}")
    return cloud_pos, threat_pos


def main():
    print("Testing whether stated focus area actually shifts skill emphasis,")
    print("or is silently ignored like other soft prompt instructions in this project.\n")

    baseline_cloud, baseline_threat = run_one(
        "", "RUN A: no stated focus (baseline)"
    )
    focus_cloud_cloud, focus_cloud_threat = run_one(
        "I want to focus on Cloud Security specifically.",
        "RUN B: goals mention focusing on Cloud Security"
    )
    focus_threat_cloud, focus_threat_threat = run_one(
        "I want to focus on Threat Intelligence specifically.",
        "RUN C: goals mention focusing on Threat Intelligence"
    )

    print("\n" + "=" * 70)
    print("ANALYSIS")
    print("=" * 70)

    # Compares against absolute index 0, not the baseline position --
    # comparing against baseline is flawed when baseline coincidentally
    # already has the skill at index 0 (nothing earlier to move it to).
    # This checks what the fix actually guarantees: does the stated-focus
    # skill end up at absolute index 0 of its phase, regardless of where
    # baseline happened to put it.
    cloud_at_front_when_focused = focus_cloud_cloud is not None and focus_cloud_cloud[1] == 0
    threat_at_front_when_focused = focus_threat_threat is not None and focus_threat_threat[1] == 0

    print(f"Cloud Security at index 0 of its phase in Run B (focused on it)? {cloud_at_front_when_focused}")
    print(f"Threat Intelligence at index 0 of its phase in Run C (focused on it)? {threat_at_front_when_focused}")

    if cloud_at_front_when_focused and threat_at_front_when_focused:
        print("\nPASS: BOTH stated-focus skills correctly land at the front of their")
        print("phase when named as the focus -- the deterministic code-level fix works.")
    elif not cloud_at_front_when_focused and not threat_at_front_when_focused:
        print("\nFAIL: neither stated-focus skill was moved to the front -- the fix is")
        print("not being applied correctly.")
    else:
        print("\nMIXED: one focus statement worked, the other didn't -- worth")
        print("investigating which specific case failed and why.")


if __name__ == "__main__":
    main()