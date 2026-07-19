import os
import json
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

def run_explainability_agent(profile: dict, skill_gap: dict, market_data: dict, roadmap: dict) -> dict:
    phases_summary = ""
    for phase in roadmap.get("roadmap", []):
        # Build a short factual line per recommended course (name, real
        # duration, key skills taught) so the prompt has concrete course
        # evidence to reference, not just the skill/week/milestone summary.
        course_lines = []
        for r in phase.get("resources", []):
            if r.get("duration_weeks") is not None:
                bits = [f"\"{r['name']}\" (~{r['duration_weeks']} weeks)"]
            else:
                bits = [f"\"{r['name']}\""]
            taught = r.get("skills") or []
            if taught:
                bits.append(f"teaches: {', '.join(taught[:4])}")
            covers = r.get("covers_skills") or []
            if len(covers) > 1:
                bits.append(f"also covers: {', '.join(c for c in covers if c)}")
            course_lines.append("  - " + " — ".join(bits))
        courses_block = "\n".join(course_lines) if course_lines else "  (no specific course matched; general search suggested)"

        phases_summary += f"""
Phase {phase['phase']} - {phase['phase_name']}:
  Skills: {', '.join(phase['skills_to_learn'])}
  Duration: {phase['estimated_weeks']} weeks
  Milestone: {phase['milestone']}
  Recommended courses:
{courses_block}
"""

    num_phases = len(roadmap.get("roadmap", []))

    rag_context = market_data.get("rag_context", "")

    prompt = f"""
You are an explainable AI assistant for ICT career guidance. Your job is to explain
clearly and simply WHY each part of the career roadmap was recommended.

RETRIEVED MARKET KNOWLEDGE (use this as your evidence source):
{rag_context}

USER PROFILE:
- Current role: {profile['current_role']}
- Current skills: {', '.join(profile['current_skills'])}
- Target role: {profile['target_role']}

SKILL GAP:
- Gap percentage: {skill_gap['gap_percentage']}%
- Matched skills: {', '.join(skill_gap['matched_skills'])}
- Missing required skills: {', '.join(skill_gap['missing_required_skills'])}
- Missing advanced skills: {', '.join(skill_gap['missing_advanced_skills'])}

MARKET DATA:
- Demand trend: {market_data['demand_trend']}
- Market summary: {market_data['demand_summary']}
- Average salary: MYR {market_data['avg_salary_myr']}
- Top certifications: {', '.join(market_data['top_certifications'])}
- Soft skills needed: {', '.join(market_data['soft_skills_needed'])}

ROADMAP PHASES:
{phases_summary}

Return ONLY a valid JSON object with this exact structure.
You MUST generate a phase_explanation entry for ALL {num_phases} phases — not just phase 1.
Base all explanations on the retrieved market knowledge above AND on the Recommended
courses listed under each phase.
REQUIRED: for any phase whose Recommended courses list a real course (not a
"no specific course matched" placeholder), market_evidence or expected_outcome for
that phase MUST explicitly name at least one of those courses and reference its
real duration and/or a real skill it teaches (e.g. "the Tableau course (~19.6 weeks)
teaches Data Visualization directly"). Only fall back to purely generic market
statistics for phases where no specific course was matched:
{{
  "overall_summary": "2-3 sentence plain English summary of why this roadmap was generated",
  "phase_explanations": [
    {{
      "phase": 1,
      "why_this_phase": "explain why these skills were prioritised first",
      "market_evidence": "cite specific data from the retrieved market knowledge",
      "expected_outcome": "what the user gains from completing this phase"
    }},
    {{
      "phase": 2,
      "why_this_phase": "explain why these skills come in phase 2",
      "market_evidence": "cite specific data from the retrieved market knowledge",
      "expected_outcome": "what the user gains from completing this phase"
    }},
    {{
      "phase": 3,
      "why_this_phase": "explain why these skills come in phase 3",
      "market_evidence": "cite specific data from the retrieved market knowledge",
      "expected_outcome": "what the user gains from completing this phase"
    }}
  ],
  "trust_indicators": [
    "specific fact from retrieved market knowledge supporting this roadmap",
    "specific fact from retrieved market knowledge supporting this roadmap",
    "specific fact from retrieved market knowledge supporting this roadmap"
  ]
}}

Write in simple, friendly language a student can understand.
Return only the JSON object. No explanation, no markdown, no code blocks.
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3
    )

    raw = response.choices[0].message.content.strip()

    try:
        explanation = json.loads(raw)
    except json.JSONDecodeError:
        explanation = {
            "overall_summary": "Explanation could not be generated.",
            "phase_explanations": [],
            "trust_indicators": []
        }

    # GPT doesn't reliably cite course names/durations or match the exact
    # phase count from the prompt, so both are enforced in code instead:
    # phase_explanations is filtered down to only phases that actually
    # exist in the roadmap, and course_evidence is attached below directly
    # from the roadmap's own resource data.
    phases_by_number = {p.get("phase"): p for p in roadmap.get("roadmap", [])}
    explanation["phase_explanations"] = [
        phase_exp for phase_exp in explanation.get("phase_explanations", [])
        if phase_exp.get("phase") in phases_by_number
    ]

    for phase_exp in explanation.get("phase_explanations", []):
        phase = phases_by_number.get(phase_exp.get("phase"))
        if not phase:
            continue
        evidence_lines = []
        for r in phase.get("resources", []):
            if not r.get("name") or r["name"].startswith("Search '"):
                continue  # no real course matched for this skill, nothing factual to cite
            line = f"\"{r['name']}\""
            if r.get("duration_weeks") is not None:
                line += f" (~{r['duration_weeks']} weeks)"
            taught = r.get("skills") or []
            if taught:
                line += f", teaching {', '.join(taught[:3])}"
            covers = r.get("covers_skills") or []
            if len(covers) > 1:
                line += f" (also covers {', '.join(c for c in covers if c != covers[0])})"
            evidence_lines.append(line)
        phase_exp["course_evidence"] = evidence_lines  # [] if only fallback resources

    return explanation


if __name__ == "__main__":
    test_profile = {
        "current_role": "Student",
        "current_skills": ["Python", "SQL", "Excel"],
        "target_role": "Data Analyst",
        "experience_years": 0
    }

    test_skill_gap = {
        "target_role": "Data Analyst",
        "matched_skills": ["Python", "SQL", "Excel"],
        "missing_required_skills": ["Power BI", "Statistics", "Data Visualization"],
        "missing_advanced_skills": ["Tableau", "dbt", "Apache Spark", "Machine Learning basics"],
        "gap_percentage": 70,
        "avg_salary_myr": 5500,
        "demand_trend": "growing",
        "certifications": ["Google Data Analytics", "Microsoft PL-300", "IBM Data Analyst"]
    }

    test_market = {
        "target_role": "Data Analyst",
        "demand_trend": "growing",
        "demand_summary": "This role is steadily growing in demand across the Malaysian job market.",
        "avg_salary_myr": 5500,
        "entry_level_years": 0,
        "related_roles": ["Data Scientist", "Business Analyst", "ML Engineer"],
        "top_certifications": ["Google Data Analytics", "Microsoft PL-300", "IBM Data Analyst"],
        "soft_skills_needed": ["Critical thinking", "Communication", "Problem solving"]
    }

    test_roadmap = {
        "roadmap": [
            {
                "phase": 1,
                "phase_name": "Foundational Skills Development",
                "skills_to_learn": ["Power BI", "Statistics", "Data Visualization"],
                "resources": [
                    {"name": "Getting Started with Power BI Desktop (Beginner)",
                     "duration_weeks": 8.7, "skills": ["Power BI", "Data Modeling"],
                     "covers_skills": ["Power BI"]},
                    {"name": "Introduction to Statistics (Beginner)",
                     "duration_weeks": 8.7, "skills": ["Statistics", "Probability"],
                     "covers_skills": ["Statistics", "Data Visualization"]}
                ],
                "estimated_weeks": 8,
                "milestone": "Create basic data visualizations"
            },
            {
                "phase": 2,
                "phase_name": "Advanced Skills and Certification",
                "skills_to_learn": ["Tableau", "dbt", "Apache Spark", "Machine Learning basics"],
                "resources": [
                    {"name": "Data Visualization with Tableau (Beginner)",
                     "duration_weeks": 19.6, "skills": ["Tableau", "Data Visualization"],
                     "covers_skills": ["Tableau"]},
                    {"name": "Search 'dbt' courses", "duration_weeks": None,
                     "skills": [], "covers_skills": ["dbt"]},
                    {"name": "Big Data (Beginner)", "duration_weeks": 19.6,
                     "skills": ["Apache Spark", "Big Data"], "covers_skills": ["Apache Spark"]},
                    {"name": "IBM Introduction to Machine Learning (Intermediate)",
                     "duration_weeks": 19.6, "skills": ["Machine Learning"],
                     "covers_skills": ["Machine Learning basics"]}
                ],
                "estimated_weeks": 12,
                "milestone": "Complete Google Data Analytics certification"
            },
            {
                "phase": 3,
                "phase_name": "Soft Skills and Job Readiness",
                "skills_to_learn": ["Critical thinking", "Communication", "Problem solving"],
                "resources": [
                    {"name": "Search 'Critical thinking' courses", "duration_weeks": None,
                     "skills": [], "covers_skills": ["Critical thinking", "Communication", "Problem solving"]}
                ],
                "estimated_weeks": 6,
                "milestone": "Apply for Data Analyst roles"
            }
        ]
    }

    print("Running Explainability Agent — all 3 phases...")
    result = run_explainability_agent(test_profile, test_skill_gap, test_market, test_roadmap)
    print(json.dumps(result, indent=2))