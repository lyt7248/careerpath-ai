import json
import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

COURSES_PATH = "data/courses_master.json"
_courses_cache = None


def load_courses_db() -> dict:
    global _courses_cache
    if _courses_cache is not None:
        return _courses_cache
    if not os.path.exists(COURSES_PATH):
        return {}
    with open(COURSES_PATH, encoding="utf-8") as f:
        data = json.load(f)
    _courses_cache = data.get("courses", {})
    return _courses_cache


def get_courses_for_skills(skills: list) -> list:
    db = load_courses_db()
    resources = []
    seen = set()

    for skill in skills:
        matched = False
        for db_skill, courses in db.items():
            if db_skill.lower() == skill.lower():
                for course in courses[:1]:
                    name = course.get("name", "")
                    if name not in seen:
                        resources.append({
                            "name":     name,
                            "platform": course.get(
                                "platform", "Coursera"
                            ),
                            "provider": course.get("provider", "")
                        })
                        seen.add(name)
                matched = True
                break

        if not matched:
            resources.append({
                "name":     f"Search '{skill}' courses",
                "platform": "Coursera / Udemy / LinkedIn Learning",
                "provider": ""
            })

    return resources


def run_roadmap_agent(
    profile: dict,
    skill_gap: dict,
    market_data: dict
) -> dict:

    rag_context = market_data.get("rag_context", "")

    missing_required = skill_gap.get(
        "missing_required_with_priority", []
    )
    missing_advanced = skill_gap.get("missing_advanced_skills", [])
    # Same bug class as certifications below — Phase 3's soft skills came
    # straight from market_data without ever checking what the user already
    # has. Filtered here so a skill already in current_skills (however it
    # got there — onboarding, goals extraction, Tracker completion) is never
    # re-offered as something to learn.
    current_skills_lc = {s.lower() for s in profile.get("current_skills", []) or []}
    soft_skills = [
        s for s in market_data.get("soft_skills_needed", [])
        if s.lower() not in current_skills_lc
    ]

    # The ONLY technical skills the roadmap is allowed to schedule — every
    # one traces back to the role's O*NET-grounded required/advanced lists in
    # role_skills.json (the same source the Skill Gap Agent counts against).
    # This is what guarantees completing the roadmap actually closes the
    # measured gap, and that every roadmap item is evidence-backed rather
    # than freely invented by the model.
    allowed_required = [item["skill"] for item in missing_required]
    allowed_advanced = list(missing_advanced)

    # Edge case: the user has ALREADY matched every required + advanced skill
    # for this role (0% gap). Previously this silently produced EMPTY Phase 1
    # and Phase 2 — the enforcement step correctly stripped out any skill not
    # on the allowed list, but the allowed list was empty, so there was
    # nothing left to keep. Detect this and give GPT a deliberately different
    # brief: depth/specialization content instead of gap-closing content.
    # This is explicitly NOT gap-tracked — tagged "growth" later, same as
    # Phase 3 soft skills, so it's never confused with real O*NET-grounded
    # progress.
    no_gap = not allowed_required and not allowed_advanced
    related_roles_list = market_data.get("related_roles", [])

    # Never suggest a certification the user already holds as something to
    # "learn"/"prep for" — this is what was happening in the no-gap growth
    # filler: it picked straight from market_data's role-recommended
    # certifications without ever checking profile.certifications (the
    # user's ACTUALLY-held certs), so e.g. someone who already has CompTIA
    # Security+ would still see "CompTIA Security+ certification prep" in
    # their roadmap. Filtered once here and reused everywhere certs are
    # offered below (prompt text AND the deterministic rescue filler).
    held_certs_lc = {c.lower() for c in profile.get("certifications", []) or []}
    available_certs = [
        c for c in market_data.get("top_certifications", [])
        if c.lower() not in held_certs_lc
    ]

    priority_summary = ""
    for item in missing_required:
        priority_summary += (
            f"  - {item['skill']} "
            f"(market demand: {item['frequency']}%, "
            f"priority: {item['priority']})\n"
        )

    experience_relevant = profile.get("experience_relevant", True)
    experience_line = f"{profile['experience_years']} years"
    if not experience_relevant and profile["experience_years"] > 0:
        experience_line += (
            f" (in {profile.get('current_role', 'an unrelated field')}, not ICT — "
            f"treat this person as a genuine beginner for ICT-specific pacing "
            f"purposes, despite the years of unrelated work experience)"
        )

    prompt = f"""
You are an ICT career roadmap planner. Generate a structured career roadmap.

RETRIEVED MARKET KNOWLEDGE:
{rag_context}

USER PROFILE:
- Current role: {profile['current_role']}
- Current skills: {', '.join(profile['current_skills'])}
- Target role: {profile['target_role']}
- Experience: {experience_line}
- Certifications held: {', '.join(profile.get('certifications', [])) or 'None'}
- Education: {profile.get('education', 'Not specified')}
- Stated goals: {profile.get('goals', '') or 'Not specified'}

SKILL GAP:
- Matched skills: {', '.join(skill_gap['matched_skills'])}
- Missing required skills:
{priority_summary}
- Missing advanced skills: {', '.join(missing_advanced)}
- Overall gap: {skill_gap['gap_percentage']}%

MARKET CONTEXT:
- Demand trend: {market_data['demand_trend']}
- Average salary: MYR {market_data['avg_salary_myr']}
- Certifications you do NOT yet hold (only suggest from these): {', '.join(available_certs) or 'None remaining — all role-recommended certifications already held'}
- Related/senior roles: {', '.join(related_roles_list) or 'None listed'}
- Soft skills (for Phase 3 only): {', '.join(soft_skills)}

Generate exactly 3 phases. Return ONLY a valid JSON object:
{{
  "roadmap": [
    {{
      "phase": 1,
      "phase_name": "short name",
      "skills_to_learn": ["skill1", "skill2"],
      "estimated_weeks": 8,
      "milestone": "what the user can do after this phase"
    }}
  ]
}}
"""

    if no_gap:
        prompt += f"""
SPECIAL CASE — the user has ALREADY matched every required and advanced
skill tracked for this role (0% gap, nothing left to close). Do NOT invent
a fake gap. Instead:
- Phase 1: build around earning certifications from the "Certifications you
  do NOT yet hold" list above (deepen and prove existing skills) — these are
  real, not gap-tracked. NEVER suggest a certification already in
  "Certifications held" in the user profile above — the user already has it.
- Phase 2: build around specialising toward one of the related/senior roles
  listed above, or deepening expertise via a portfolio/practical project —
  again not gap-tracked, this is forward growth beyond the baseline.
- Phase 3: soft skills / portfolio / job readiness, as usual.
- "skills_to_learn" in Phase 1/2 may reference certification names or
  specialization focus areas (not invented "required skill" names) — be
  honest that this is depth/breadth growth, not closing a measured gap.
"""
    else:
        prompt += f"""
CRITICAL CONSTRAINT — read carefully:
- For Phase 1 and Phase 2, you may ONLY use skills from these exact lists.
  Do NOT invent, rename, paraphrase, or add any other technical skills —
  every technical skill must come VERBATIM from one of these:
    * Allowed required skills: {', '.join(allowed_required) or '(none)'}
    * Allowed advanced skills: {', '.join(allowed_advanced) or '(none)'}
- Phase 3 is for soft skills / portfolio / job readiness only.

Rules:
- Phase 1: highest frequency missing REQUIRED skills first (from allowed required list)
- Phase 2: remaining required skills plus the allowed ADVANCED skills
- Phase 3: soft skills, portfolio building, job readiness (NOT technical skills)
- Distribute ALL allowed required and advanced skills across Phases 1-2 —
  drop none, add none outside the allowed lists.
"""

    prompt += f"""
- Estimate weeks based on user experience level. If the experience is
  flagged above as being in an unrelated field, do not let the raw
  number of years shorten the pacing — treat the ICT-specific learning
  curve as starting close to zero regardless of general work seniority.
- If the stated goals mention a timeframe or urgency (e.g. "within 3 months",
  "as soon as possible", "slowly while working full-time"), adjust
  estimated_weeks per phase to realistically reflect that — compress or
  extend pacing without skipping required skills.
- If the stated goals mention a specific focus area (e.g. "want to focus on
  machine learning", "interested in freelancing"), let that influence which
  skills or certifications are emphasised within the 3 phases.
- Do NOT include resources — they will be added separately
- Return only the JSON. No explanation, no markdown.
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )

    raw = response.choices[0].message.content.strip()

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        roadmap_data = json.loads(raw)
    except json.JSONDecodeError:
        return {"roadmap": [], "error": "Failed to parse roadmap"}

    # --- Post-generation enforcement (don't trust the prompt alone) ---
    # The prompt ASKS the model to stay within the allowed lists, but we
    # enforce it in code so an invented skill can never slip through. For
    # Phases 1-2, every technical skill is matched (case-insensitively)
    # against the allowed required/advanced lists; anything not in them is
    # dropped. Each surviving skill is tagged with its provenance ("core" =
    # O*NET required, "advanced" = O*NET advanced) so the UI can show which
    # completions actually move the skill gap. Phase 3 skills are tagged
    # "soft" and pass through untouched — they're intentionally outside the
    # technical gap.
    allowed_required_lc = {s.lower(): s for s in allowed_required}
    allowed_advanced_lc = {s.lower(): s for s in allowed_advanced}

    # CROSS-PHASE DEDUPLICATION: the loop below previously filtered each
    # phase independently — it checked "is this skill allowed" but never
    # checked "has this skill already been placed in an earlier phase."
    # If GPT's raw output happened to list the same skill in two phases
    # (e.g. "Penetration Testing" in both Phase 1 and Phase 2), both would
    # independently pass the filter and both would keep it, since neither
    # phase knew what the other contained. assigned_lc tracks every skill
    # already placed, in phase order, so a repeat anywhere later is dropped.
    assigned_lc = set()

    for phase in roadmap_data.get("roadmap", []):
        phase_num = phase.get("phase", 0)
        raw_skills = phase.get("skills_to_learn", []) or []

        if phase_num >= 3 or no_gap:
            # Soft-skills phase, OR the no-gap special case (Phase 1/2 content
            # is depth/specialization, not gap-closing — nothing to enforce
            # against an empty allowed list, so pass through and tag honestly
            # as "growth" rather than falsely implying it's core/advanced
            # O*NET-tracked content).
            tag = "soft" if phase_num >= 3 else "growth"
            kept, tags = [], {}
            for s in raw_skills:
                key = s.lower()
                if key in current_skills_lc:
                    # GPT was told not to suggest already-known skills, but
                    # the prompt is advisory, not enforced — this is the
                    # actual enforcement. Without it, a soft skill already
                    # in current_skills (however it got there) would still
                    # show up as "Not Started" in the Tracker.
                    print(f"[Roadmap] Dropped already-known skill from Phase {phase_num}: '{s}'")
                    continue
                if key in assigned_lc:
                    print(f"[Roadmap] Dropped duplicate '{s}' from Phase {phase_num} (already in an earlier phase)")
                    continue
                kept.append(s)
                tags[s] = tag
                assigned_lc.add(key)
            phase["skills_to_learn"] = kept
            phase["skill_tags"] = tags
        else:
            kept = []
            tags = {}
            for s in raw_skills:
                key = s.lower()
                if key in assigned_lc:
                    print(f"[Roadmap] Dropped duplicate '{s}' from Phase {phase_num} (already in an earlier phase)")
                    continue
                if key in allowed_required_lc:
                    canonical = allowed_required_lc[key]
                    kept.append(canonical)
                    tags[canonical] = "core"
                    assigned_lc.add(key)
                elif key in allowed_advanced_lc:
                    canonical = allowed_advanced_lc[key]
                    kept.append(canonical)
                    tags[canonical] = "advanced"
                    assigned_lc.add(key)
                else:
                    # Invented / hallucinated skill not traceable to O*NET — drop it.
                    print(f"[Roadmap] Dropped non-O*NET skill from Phase {phase_num}: '{s}'")
            phase["skills_to_learn"] = kept
            phase["skill_tags"] = tags

    # Safety net: make sure NO allowed technical skill got lost entirely. If
    # the model dropped any required/advanced skill, append the leftovers to
    # the last technical phase (Phase 2 if present, else Phase 1) so the
    # roadmap always covers the full gap — otherwise 100% completion couldn't
    # reach 0% gap.
    scheduled = set()
    for phase in roadmap_data.get("roadmap", []):
        if phase.get("phase", 0) < 3:
            scheduled.update(s.lower() for s in phase.get("skills_to_learn", []))

    leftovers = []
    for key, canonical in {**allowed_required_lc, **allowed_advanced_lc}.items():
        if key not in scheduled:
            leftovers.append((canonical, "core" if key in allowed_required_lc else "advanced"))

    if leftovers:
        tech_phases = [p for p in roadmap_data.get("roadmap", []) if p.get("phase", 0) < 3]
        target_phase = tech_phases[-1] if tech_phases else (
            roadmap_data["roadmap"][0] if roadmap_data.get("roadmap") else None
        )
        if target_phase is not None:
            target_phase.setdefault("skills_to_learn", [])
            target_phase.setdefault("skill_tags", {})
            for canonical, tag in leftovers:
                target_phase["skills_to_learn"].append(canonical)
                target_phase["skill_tags"][canonical] = tag
                print(f"[Roadmap] Re-added dropped O*NET skill '{canonical}' to Phase {target_phase.get('phase')}")

    # FIX: the prompt's own rule ("Phase 1: highest-frequency required
    # first; Phase 2: remaining required plus advanced") deliberately lets
    # GPT leave some required skills for Phase 2 if it judges only the
    # top few high-priority enough for Phase 1. That is advisory pacing,
    # not a hard guarantee — the result is a "Core" (gap-tracked) skill can
    # end up sitting in Phase 2 alongside several "Advanced" ones, which
    # reads as if Phase 1 didn't actually close the required-skill list
    # before Phase 2 started. Enforced here instead of trusted to the
    # model: every skill tagged "core" is collected from wherever GPT put
    # it and placed in Phase 1; every skill tagged "advanced" is collected
    # and placed in Phase 2. Skipped entirely for the no-gap case, where
    # Phase 1/2 hold "growth" content instead and this distinction doesn't
    # apply.
    technical_phases = [
        p for p in roadmap_data.get("roadmap", []) if p.get("phase", 0) < 3
    ]
    if not no_gap and len(technical_phases) >= 2:
        phase1, phase2 = technical_phases[0], technical_phases[1]

        all_core, all_advanced = [], []
        for p in technical_phases:
            for s in p.get("skills_to_learn", []):
                tag = p.get("skill_tags", {}).get(s)
                if tag == "core":
                    all_core.append(s)
                elif tag == "advanced":
                    all_advanced.append(s)

        moved_from_phase2 = {
            s for s in phase2.get("skills_to_learn", [])
            if phase2.get("skill_tags", {}).get(s) == "core"
        }
        moved_from_phase1 = {
            s for s in phase1.get("skills_to_learn", [])
            if phase1.get("skill_tags", {}).get(s) == "advanced"
        }
        anything_moved = bool(moved_from_phase2 or moved_from_phase1)
        if moved_from_phase2:
            print(f"[Roadmap] Moved {len(moved_from_phase2)} required skill(s) "
                  f"out of Phase 2 into Phase 1 so all required skills stay "
                  f"together: {sorted(moved_from_phase2)}")

        # dict.fromkeys preserves original relative order while deduplicating
        phase1["skills_to_learn"] = list(dict.fromkeys(all_core))
        phase1["skill_tags"] = {s: "core" for s in phase1["skills_to_learn"]}

        phase2["skills_to_learn"] = list(dict.fromkeys(all_advanced))
        phase2["skill_tags"] = {s: "advanced" for s in phase2["skills_to_learn"]}

        # Only re-split week estimates if something actually moved — GPT's
        # own per-phase pacing judgment (which can legitimately weigh a
        # skill's difficulty, not just count) is otherwise left alone.
        # When a move DOES happen, the combined Phase 1 + Phase 2 duration is
        # preserved; only how it's divided between them changes, based on
        # the new skill counts.
        if anything_moved:
            total_weeks = (phase1.get("estimated_weeks", 0) or 0) + (phase2.get("estimated_weeks", 0) or 0)
            total_skills = len(phase1["skills_to_learn"]) + len(phase2["skills_to_learn"])
            if total_weeks > 0 and total_skills > 0:
                phase1["estimated_weeks"] = max(1, round(total_weeks * len(phase1["skills_to_learn"]) / total_skills))
                phase2["estimated_weeks"] = max(1, total_weeks - phase1["estimated_weeks"])

        # hard guarantee for irrelevant-experience pacing, replacing
        # the prompt-only instruction above (which GPT could simply not
        # follow). If experience_relevant is False, the combined Phase 1 +
        # Phase 2 duration can never fall below a fixed, code-defined floor
        # regardless of what GPT actually returned — years spent in an
        # unrelated field can no longer silently compress the roadmap.
        # MIN_WEEKS_PER_REQUIRED_SKILL / MIN_WEEKS_PER_ADVANCED_SKILL are a
        # simple, adjustable baseline (advanced skills assumed to take
        # somewhat longer than required ones); if GPT's total already
        # meets or exceeds the floor, nothing here changes at all.
        if not profile.get("experience_relevant", True):
            MIN_WEEKS_PER_REQUIRED_SKILL = 2
            MIN_WEEKS_PER_ADVANCED_SKILL = 3
            min_total_weeks = (
                len(allowed_required) * MIN_WEEKS_PER_REQUIRED_SKILL +
                len(allowed_advanced) * MIN_WEEKS_PER_ADVANCED_SKILL
            )
            actual_total_weeks = (phase1.get("estimated_weeks", 0) or 0) + (phase2.get("estimated_weeks", 0) or 0)

            if min_total_weeks > 0 and actual_total_weeks < min_total_weeks:
                p1_skill_count = len(phase1.get("skills_to_learn", []))
                p2_skill_count = len(phase2.get("skills_to_learn", []))
                total_skill_count = max(1, p1_skill_count + p2_skill_count)
                phase1["estimated_weeks"] = max(1, round(min_total_weeks * p1_skill_count / total_skill_count))
                phase2["estimated_weeks"] = max(1, min_total_weeks - phase1["estimated_weeks"])
                print(f"[Roadmap] Irrelevant experience: pacing raised from "
                      f"{actual_total_weeks} to {min_total_weeks} weeks total "
                      f"(floor: {MIN_WEEKS_PER_REQUIRED_SKILL}wk/required + "
                      f"{MIN_WEEKS_PER_ADVANCED_SKILL}wk/advanced skill)")

    used_growth_certs = set()
    used_growth_roles = set()
    for phase in roadmap_data.get("roadmap", []):
        phase_num = phase.get("phase", 0)
        if phase_num >= 3:
            continue
        if phase.get("skills_to_learn"):
            continue  # already has content, nothing to rescue

        filler = []
        certs = available_certs
        roles = market_data.get("related_roles", [])

        for c in certs:
            if c not in used_growth_certs:
                filler.append(f"{c} certification prep")
                used_growth_certs.add(c)
                break
        for r in roles:
            if r not in used_growth_roles and len(filler) < 2:
                filler.append(f"{r} specialization track")
                used_growth_roles.add(r)
                break
        if not filler:
            filler = ["Portfolio project demonstrating current skills"]

        phase["skills_to_learn"] = filler
        phase.setdefault("skill_tags", {})
        for f in filler:
            phase["skill_tags"][f] = "growth"
        print(f"[Roadmap] Phase {phase_num} ended up empty after filtering — "
              f"rescued with growth content: {filler}")

    for phase in roadmap_data.get("roadmap", []):
        skills = phase.get("skills_to_learn", [])
        phase["resources"] = get_courses_for_skills(skills)

    return roadmap_data


if __name__ == "__main__":
    test_profile = {
        "current_role": "Computer Science Student",
        "current_skills": ["Python", "SQL", "Excel"],
        "target_role": "Data Analyst",
        "experience_years": 0,
        "certifications": [],
        "education": "Bachelor of Computer Science"
    }

    test_skill_gap = {
        "target_role": "Data Analyst",
        "matched_skills": ["SQL", "Python", "Microsoft Excel"],
        "missing_required_skills": [
            "Microsoft Power BI", "Tableau", "Statistics"
        ],
        "missing_required_with_priority": [
            {"skill": "Microsoft Power BI",
             "frequency": 54, "priority": "medium"},
            {"skill": "Tableau",
             "frequency": 54, "priority": "medium"},
            {"skill": "Statistics",
             "frequency": 3, "priority": "low"}
        ],
        "missing_advanced_skills": [
            "R", "Machine Learning basics", "Apache Spark"
        ],
        "gap_percentage": 75,
    }

    test_market = {
        "target_role": "Data Analyst",
        "demand_trend": "growing",
        "demand_summary": "Growing demand.",
        "avg_salary_myr": 5500,
        "entry_level_years": 0,
        "related_roles": ["Data Scientist", "Business Analyst"],
        "top_certifications": [
            "Google Data Analytics", "Microsoft PL-300"
        ],
        "soft_skills_needed": ["Critical Thinking", "Communication"],
        "core_tasks": ["Analyse data", "Create dashboards"],
        "rag_context": (
            "Role: Data Analyst\n"
            "Required skills: SQL, Python, Power BI"
        )
    }

    print("Running Roadmap Agent...")
    result = run_roadmap_agent(
        test_profile, test_skill_gap, test_market
    )
    print(json.dumps(result, indent=2))