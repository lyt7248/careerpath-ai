import json
import os
import sys
import re
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from openai import OpenAI
from dotenv import load_dotenv
from utils.course_links import build_coursera_link
from sentence_transformers import SentenceTransformer, util

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

COURSES_PATH = "data/courses_master.json"
_courses_cache = None

# Semantic matching (same all-MiniLM-L6-v2 model used in skill_gap_agent.py)
# for detecting a stated focus area, so a paraphrase like "securing cloud
# infrastructure" is still recognised as "Cloud Security". Model is lazily
# loaded and cached once per process.
_embedding_model_cache = None
# Threshold tested against 7 cases: unrelated pairs scored 0.107-0.215,
# genuine matches (including paraphrases) scored 0.380-0.792. 0.35 sits in
# the gap between the two clusters.
FOCUS_AREA_SIMILARITY_THRESHOLD = 0.35


def _get_embedding_model():
    global _embedding_model_cache
    if _embedding_model_cache is None:
        _embedding_model_cache = SentenceTransformer('all-MiniLM-L6-v2')
    return _embedding_model_cache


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
    # Maps a course name to its index in `resources`, so a second skill
    # matching the same course merges into the existing card instead of
    # duplicating it.
    course_index = {}

    for skill in skills:
        matched = False
        for db_skill, courses in db.items():
            if db_skill.lower() == skill.lower():
                for course in courses[:1]:
                    name = course.get("name", "")
                    if name in course_index:
                        idx = course_index[name]
                        if skill not in resources[idx]["covers_skills"]:
                            resources[idx]["covers_skills"].append(skill)
                    else:
                        real_url = course.get("url")
                        resources.append({
                            "name":     name,
                            "platform": course.get(
                                "platform", "Coursera"
                            ),
                            "provider": course.get("provider", ""),
                            "link":     real_url if real_url else build_coursera_link(name),
                            "skills":   course.get("skills", []),
                            "duration_weeks": course.get("duration_weeks"),
                            "match_score": course.get("match_score"),
                            "covers_skills": [skill]
                        })
                        course_index[name] = len(resources) - 1
                matched = True
                break

        if not matched:
            resources.append({
                "name":     f"Search '{skill}' courses",
                "platform": "Coursera / Udemy / LinkedIn Learning",
                "provider": "",
                "link":     build_coursera_link(skill),
                "skills":   [],
                "duration_weeks": None,
                "match_score": None,
                "covers_skills": [skill]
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
    # Filter out soft skills the user already has so they're never re-offered.
    current_skills_lc = {s.lower() for s in profile.get("current_skills", []) or []}
    soft_skills = [
        s for s in market_data.get("soft_skills_needed", [])
        if s.lower() not in current_skills_lc
    ]

    # The only technical skills the roadmap is allowed to schedule — traced
    # back to role_skills.json's O*NET-grounded required/advanced lists, the
    # same source the Skill Gap Agent counts against.
    allowed_required = [item["skill"] for item in missing_required]
    allowed_advanced = list(missing_advanced)

    # Edge case: the user has already matched every required + advanced
    # skill (0% gap). In this case, give GPT a different brief: depth/
    # specialization content instead of gap-closing content, tagged
    # "growth" later so it's never confused with real O*NET-tracked progress.
    no_gap = not allowed_required and not allowed_advanced
    related_roles_list = market_data.get("related_roles", [])

    # Filter out certifications the user already holds so they're never
    # suggested again — reused everywhere certs are offered below.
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

    # background_relevance (from profile_agent.py, considers both
    # current_role and education) scales raw experience_years down to an
    # effective value for pacing — applied unconditionally, since a
    # student's education-based relevance matters even at 0 years. Same
    # scaling used in job_recommender_agent.py's get_user_level(), for
    # consistency. Giving GPT this pre-computed number rather than raw
    # years plus a qualitative description avoids leaving the scaling to
    # the model's own inference.
    background_relevance = profile.get("background_relevance", "low")
    raw_years = profile["experience_years"]
    if background_relevance == "low":
        effective_experience_years = 0
    elif background_relevance == "medium":
        effective_experience_years = raw_years // 2
    else:  # "high"
        effective_experience_years = raw_years

    print(f"[Roadmap] background_relevance={background_relevance!r} "
          f"(raw_years={raw_years}, effective_experience_years={effective_experience_years}) "
          f"-- current_role={profile.get('current_role')!r}, "
          f"target_role={profile.get('target_role')!r}")

    relevance_notes = {
        "high": "current background is closely aligned with the target role "
                "already; the full years of experience count toward pacing, "
                "and a faster pace toward advanced content is reasonable",
        "medium": "current background has genuine but partial overlap with "
                  "the target role; only roughly half the raw years should "
                  "count toward pacing -- pace as a motivated but only "
                  "partially-prepared learner, not a complete beginner and "
                  "not someone already doing this work",
        "low": "current background has little meaningful day-to-day overlap "
               "with the target role, regardless of raw years elsewhere or "
               "how technical that background is; none of the raw years "
               "should count toward pacing -- treat this person as a "
               "genuine beginner for this specific target role",
    }
    experience_line = (
        f"{raw_years} years total work experience, of which approximately "
        f"{effective_experience_years} year(s) are considered relevant to "
        f"pacing toward THIS target role (background relevance: "
        f"{background_relevance} — {relevance_notes.get(background_relevance, relevance_notes['low'])})"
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

    # --- Post-generation enforcement ---
    # Every technical skill in Phases 1-2 is matched (case-insensitively)
    # against the allowed required/advanced lists; anything not in them is
    # dropped. Surviving skills are tagged with provenance ("core" = O*NET
    # required, "advanced" = O*NET advanced) so the UI can show which
    # completions move the skill gap. Phase 3 skills are tagged "soft" and
    # pass through untouched.
    allowed_required_lc = {s.lower(): s for s in allowed_required}
    allowed_advanced_lc = {s.lower(): s for s in allowed_advanced}

    # CROSS-PHASE DEDUPLICATION: tracks every skill already placed in an
    # earlier phase, so a skill GPT repeats across phases isn't kept twice.
    assigned_lc = set()

    # For a job-specific target, Phase 3's soft skills come from generic
    # role-category data, not the specific job posting, so they're
    # discarded below rather than shown. Computed here so both the phase
    # loop and the growth-filler section later can use it.
    is_job_specific_target = bool(profile.get("target_job_required_skills"))

    for phase in roadmap_data.get("roadmap", []):
        phase_num = phase.get("phase", 0)
        raw_skills = phase.get("skills_to_learn", []) or []

        if is_job_specific_target and phase_num >= 3:
            # Discard the soft-skills phase; it's later removed from the
            # roadmap entirely rather than shown with non-job-specific content.
            phase["skills_to_learn"] = []
            phase["skill_tags"] = {}
            continue

        if phase_num >= 3 or no_gap:
            # Soft-skills phase, or the no-gap case (Phase 1/2 is
            # depth/specialization content, tagged "growth" rather than
            # core/advanced).
            tag = "soft" if phase_num >= 3 else "growth"
            kept, tags = [], {}
            for s in raw_skills:
                key = s.lower()
                if key in current_skills_lc:
                    # Enforce "don't suggest already-known skills" in code,
                    # since the prompt instruction alone is advisory.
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

    # Safety net: if the model dropped any required/advanced skill, append
    # the leftovers to the last technical phase so the roadmap always
    # covers the full gap.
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

    # If the user stated a focus area in their goals, move any matching
    # skill to the front of whichever phase it's already in (reorders
    # within a phase only, never moves a skill between phases). Uses
    # semantic matching so a paraphrase ("securing cloud infrastructure")
    # still matches the skill name ("Cloud Security").
    goals_text = (profile.get('goals', '') or '').strip()
    if goals_text:
        all_phase_skills = [
            s for phase in roadmap_data.get("roadmap", [])
            for s in phase.get("skills_to_learn", [])
        ]
        if all_phase_skills:
            try:
                model = _get_embedding_model()
                goals_embedding = model.encode(goals_text, convert_to_tensor=True)
                skill_embeddings = model.encode(all_phase_skills, convert_to_tensor=True)
                similarities = util.cos_sim(goals_embedding, skill_embeddings)[0]
                matched_skill_set = {
                    all_phase_skills[i]
                    for i, score in enumerate(similarities)
                    if float(score) >= FOCUS_AREA_SIMILARITY_THRESHOLD
                }
                if matched_skill_set:
                    print(f"[Roadmap] Stated focus area semantically matched "
                          f"skill(s) {sorted(matched_skill_set)} (threshold "
                          f"{FOCUS_AREA_SIMILARITY_THRESHOLD})")
            except Exception as e:
                print(f"[Roadmap] Focus-area semantic matching failed, "
                      f"skipping this refinement: {type(e).__name__}: {e}")
                matched_skill_set = set()

            for phase in roadmap_data.get("roadmap", []):
                skills = phase.get("skills_to_learn", [])
                focus_matches = [s for s in skills if s in matched_skill_set]
                if focus_matches:
                    remaining = [s for s in skills if s not in focus_matches]
                    phase["skills_to_learn"] = focus_matches + remaining
                    print(f"[Roadmap] Moved stated-focus skill(s) {focus_matches} "
                          f"to the front of Phase {phase.get('phase')}")

    # Enforce that all "core" (required) skills end up in Phase 1 and all
    # "advanced" skills end up in Phase 2, regardless of which phase GPT
    # originally placed them in. Skipped for the no-gap case, where
    # Phase 1/2 hold "growth" content instead.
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

        # Only re-split week estimates if something actually moved. The
        # combined Phase 1 + Phase 2 duration is preserved; only the split
        # between them changes, based on the new skill counts.
        if anything_moved:
            total_weeks = (phase1.get("estimated_weeks", 0) or 0) + (phase2.get("estimated_weeks", 0) or 0)
            total_skills = len(phase1["skills_to_learn"]) + len(phase2["skills_to_learn"])
            if total_weeks > 0 and total_skills > 0:
                phase1["estimated_weeks"] = max(1, round(total_weeks * len(phase1["skills_to_learn"]) / total_skills))
                phase2["estimated_weeks"] = max(1, total_weeks - phase1["estimated_weeks"])

        # Pacing floor comes from the real course-duration check below
        # (actual Coursera durations), which applies to all users.

    # For a job-specific target, generic role-wide growth filler
    # (certifications/specializations unrelated to the actual posting)
    # would be misleading, so it's skipped below (is_job_specific_target
    # was already computed above the phase-processing loop).

    used_growth_certs = set()
    used_growth_roles = set()
    for phase in roadmap_data.get("roadmap", []):
        phase_num = phase.get("phase", 0)
        if phase_num >= 3:
            continue
        if phase.get("skills_to_learn"):
            continue  # already has content, nothing to rescue

        if is_job_specific_target:
            # Left empty here; removed from the roadmap entirely below.
            phase["skills_to_learn"] = []
            phase.setdefault("skill_tags", {})
            continue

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

    # For a job-specific target, any phase with no skills at all is removed
    # entirely rather than shown as an empty placeholder phase. Remaining
    # phases are renumbered sequentially so there's no gap (e.g. "Phase 1"
    # followed by "Phase 3"). run_explainability_agent counts len(roadmap)
    # directly, so it only generates explanations for phases that exist.
    if is_job_specific_target:
        before_count = len(roadmap_data.get("roadmap", []))
        roadmap_data["roadmap"] = [
            phase for phase in roadmap_data.get("roadmap", [])
            if phase.get("skills_to_learn")
        ]
        after_count = len(roadmap_data["roadmap"])
        if after_count < before_count:
            print(f"[Roadmap] Job-specific target: removed {before_count - after_count} "
                  f"empty phase(s) entirely rather than showing them with no real content")
        for new_num, phase in enumerate(roadmap_data["roadmap"], start=1):
            phase["phase"] = new_num

    for phase in roadmap_data.get("roadmap", []):
        skills = phase.get("skills_to_learn", [])
        phase["resources"] = get_courses_for_skills(skills)

    # --- Real course-duration consistency check ---
    # Phase pacing is checked against real course durations from
    # courses_master.json, applied per phase with three-way priority:
    #   1. User stated a time constraint -> keep the LLM's estimate; real
    #      duration is logged as reference only.
    #   2. No stated constraint, real duration available -> raise the
    #      estimate to match if it exceeds the LLM's own estimate.
    #   3. No stated constraint, no real duration data -> keep unchanged.
    # A stated time constraint is detected via a keyword/pattern heuristic
    # over the free-text goals.
    def _has_stated_time_constraint(goals_text: str) -> bool:
        if not goals_text:
            return False
        text = goals_text.lower()
        patterns = [
            r'\d+\s*(day|days|week|weeks|month|months|year|years)\b',
            r'\bas soon as possible\b', r'\basap\b', r'\bquickly\b',
            r'\burgent(ly)?\b', r'\bdeadline\b', r'\bby (january|february|march|'
            r'april|may|june|july|august|september|october|november|december)\b',
            r'\bslowly\b', r'\bno rush\b', r'\btake (my|it) time\b',
        ]
        return any(re.search(p, text) for p in patterns)

    user_goals_text = profile.get('goals', '') or ''
    user_has_time_constraint = _has_stated_time_constraint(user_goals_text)

    for phase in roadmap_data.get("roadmap", []):
        resources = phase.get("resources", [])
        total_course_weeks = 0
        has_known_duration = False
        for r in resources:
            duration = r.get("duration_weeks")
            if duration is not None:
                total_course_weeks += duration
                has_known_duration = True

        current_estimate = phase.get("estimated_weeks", 0) or 0

        if user_has_time_constraint:
            if has_known_duration:
                print(f"[Roadmap] Phase {phase.get('phase')}: user stated a "
                      f"time constraint in goals, keeping estimate at "
                      f"{current_estimate}wk (reference: real course "
                      f"duration totals {round(total_course_weeks, 1)}wk, "
                      f"not applied).")
            continue

        if has_known_duration:
            if total_course_weeks > current_estimate:
                print(f"[Roadmap] Phase {phase.get('phase')}: no stated time "
                      f"constraint, estimated_weeks ({current_estimate}) below "
                      f"real course duration total ({round(total_course_weeks, 1)}"
                      f"wk) — raising to match real data.")
                phase["estimated_weeks"] = round(total_course_weeks, 1)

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