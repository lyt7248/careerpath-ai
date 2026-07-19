# Profile Agent — parses user input (text or uploaded resume) into structured profile
# Prompt structure adapted from:
# - resume_parser.py (Skills-Gap-Analysis, github.com/AnushaUKumar)
# Key changes: replaced LLaMA/Ollama with GPT-4o-mini, added structured JSON output,
# integrated with multi-agent pipeline, added resume file support

import os
import json
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def run_profile_agent(user_input: str) -> dict:
    prompt = f"""
You are a career profile parser for ICT roles. Extract structured information
from the user input below. Be specific — do not use generic labels.

Return ONLY a valid JSON object with exactly these keys:
- current_role: string (specific job title or field — e.g. "Mechanical Engineer",
  "Fresh Graduate in IT", "Computer Science Student", "Marketing Executive".
  Never return just "working professional" or "student" — be specific.)
- current_skills: list of strings (all technical skills mentioned,
  normalised to standard names — e.g. "data viz" → "Data Visualization",
  "spreadsheets" → "Excel", "ML" → "Machine Learning")
- target_role: string (the ICT role they want to move into —
  must match one of: Data Analyst, Software Developer, Cybersecurity Analyst,
  Cloud Engineer, AI/ML Engineer, DevOps Engineer, IT Project Manager,
  Network Engineer. If unclear, pick the closest match.)
- experience_years: integer (years of PAID WORK experience specifically —
  not years spent studying. Use 0 if student or not mentioned. This is a
  factual count of work history only; how relevant that background is to
  target_role is captured separately below in background_relevance, not
  folded into this number.)
- background_relevance: string, one of "high", "medium", "low" (how
  closely current_role AND/OR education overlaps with target_role's core
  day-to-day work. Consider BOTH signals, not just current_role: for a
  student or fresh graduate, current_role is often generic ("Student",
  "Fresh Graduate") and tells you little, so their EDUCATION field (e.g.
  "Bachelor's in Artificial Intelligence" vs "Bachelor's in Software
  Engineering") is the more informative signal in that case. Use
  whichever of the two is more specific and directly comparable to
  target_role.

  This is NOT a simple ICT-vs-non-ICT check, and NOT a simple binary —
  two people can both be in ICT, or both hold CS-adjacent degrees, and
  still have meaningfully different closeness to a specific target_role.
  Two students with different degree majors targeting the same role are
  NOT automatically the same tier just because both degrees are
  "technical" — a degree specifically in the target field is closer than
  an adjacent technical degree.

  Decision rule: ask "would someone who has only ever done current_role
  (or only ever studied this education field), and nothing else, already
  be meaningfully closer to target_role's core day-to-day work than a
  complete beginner? How much closer?"
    - "high": current_role or education IS essentially the target
      specialization already, or a direct, natural progression into it.
    - "medium": current_role or education is in a genuinely adjacent
      specialization with real, but partial, skill overlap — closer than
      a complete beginner, but not already doing the target role's core work.
    - "low": little to no meaningful day-to-day overlap with target_role's
      core work, whether the field is unrelated entirely, or a different
      ICT/technical specialization with minimal shared skills or tooling.

  Examples of "high":
  - "3 years as a Junior Developer" -> "Software Developer": high
  - "Bachelor's in Artificial Intelligence" -> "AI/ML Engineer": high
    (the degree IS the target specialization)

  Examples of "medium":
  - "4 years as a Software Developer building Python web apps" ->
    "DevOps Engineer": medium (real overlap in scripting/deployment, but
    not the same day-to-day work)
  - "Bachelor's in Software Engineering" -> "AI/ML Engineer": medium
    (strong programming/CS fundamentals overlap, but the degree itself
    is not AI-specialized — DELIBERATELY not the same tier as a
    Bachelor's in AI targeting the same role, even though both degrees
    are clearly technical/ICT)

  Examples of "low" (do not default to "high"/"medium" just because both
  roles or fields are technical or ICT-adjacent):
  - "3 years as a Marketing Executive" -> "Data Analyst": low
  - "10 years as a Mechanical Engineer" -> "AI/ML Engineer": low
  - "8 years as a Network Engineer managing routers and VPNs" ->
    "Data Scientist": low (both ICT, but network administration and data
    science share almost no day-to-day tooling, skills, or workflow)
  - "6 years as a Cybersecurity Analyst" -> "Cloud Engineer": low (both
    security/ICT-adjacent, but incident response does not directly build
    toward cloud infrastructure work)
  - "2 years as an IT Support Technician troubleshooting hardware" ->
    "Software Developer": low (help-desk work does not build toward
    software engineering skills, despite both being "IT" roles)

  MECHANICAL TIE-BREAKER RULE (apply this check explicitly, do not rely
  on judgment alone here): identify target_role's core specialization
  word or phrase (e.g. "AI"/"Machine Learning" for AI/ML Engineer,
  "Cloud" for Cloud Engineer, "DevOps" for DevOps Engineer, "Security"/
  "Cyber" for Cybersecurity Analyst, "Network" for Network Engineer,
  "Data" for Data Analyst/Data Scientist). If that specific word or a
  direct synonym does NOT literally appear anywhere in current_role or
  education, this CANNOT be "high" — cap it at "medium" at most, even if
  the field is otherwise a closely related technical/CS discipline. Only
  return "high" when the specialization itself is explicitly named in
  current_role or education, not merely implied by a general technical
  background. For example: "Bachelor's in Software Engineering" targeting
  "AI/ML Engineer" must be capped at "medium", since "AI" or "Machine
  Learning" does not appear in the degree name, even though software
  engineering is a closely related technical field.

  If genuinely uncertain between two tiers after applying the rule above,
  choose the LOWER (more cautious) one — the harm of pacing a genuine
  beginner too fast outweighs the harm of being slightly too cautious
  with someone who did have some transferable background.)
- certifications: list of strings (any certifications mentioned, empty list
  if none)
- education: string (highest education level mentioned, or "Not specified")

User input:
{user_input}

Return only the JSON object. No explanation, no markdown, no code blocks.
"""

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )

    raw = response.choices[0].message.content.strip()

    try:
        profile = json.loads(raw)
    except json.JSONDecodeError:
        profile = {
            "current_role": "Unknown",
            "current_skills": [],
            "target_role": "Unknown",
            "experience_years": 0,
            "experience_relevant": True,
            "background_relevance": "low",  # safe default: treat as beginner if parsing failed
            "certifications": [],
            "education": "Not specified"
        }

    return profile


def extract_held_items_from_goals(goals_text: str) -> dict:
    """
    Extracts skills/certifications explicitly stated as already held from
    the free-text goals someone types on the Update Goals page. Kept as a
    separate, conservative call so aspirational goals text ("I want to
    learn X") can't be mistaken for held skills or destabilize the main
    profile extraction above.
    """
    if not goals_text or not goals_text.strip():
        return {"skills": [], "certifications": []}

    prompt = f"""
You are extracting facts from a short "career goals" statement someone wrote.

Find ONLY skills or certifications the person explicitly says they ALREADY
HAVE, ALREADY HOLD, or ALREADY KNOW right now.

Do NOT include anything they say they:
- want to learn / want to get
- are working toward / studying for / preparing for
- plan to pursue in the future
- are interested in

If the statement is ambiguous about whether something is already held versus
just an interest or goal, leave it out — when in doubt, exclude it.

CRITICAL — skills vs certifications are NOT interchangeable categories:
- A CERTIFICATION is a formal, named credential issued by a specific
  organisation that someone can pass/earn/hold — e.g. "CompTIA Security+",
  "AWS Certified Solutions Architect", "PMP", "CISSP". It has a recognisable
  proper name and an issuing body.
- A SKILL is everything else someone can "have" or "know" — a technology,
  tool, programming language, or general competency, INCLUDING soft skills
  like "Critical Thinking", "Communication", "Problem Solving", "Leadership".
  These are SKILLS even when the sentence uses the word "have" (e.g. "I have
  strong critical thinking" -> skills: ["Critical Thinking"], NOT a
  certification — it has no issuing body and isn't a formal credential).
- If something doesn't sound like a real, nameable third-party credential,
  it is a skill, not a certification. When unsure which category, classify
  it as a skill.

Examples:
- "I already have a CompTIA Security+ certification" -> certifications: ["CompTIA Security+"]
- "I'm studying for the CEH exam" -> certifications: [] (not held yet, just studying)
- "I already know Python and have AWS Certified Solutions Architect" ->
  skills: ["Python"], certifications: ["AWS Certified Solutions Architect"]
- "I want to learn Python and eventually get CISSP" -> skills: [], certifications: []
- "I have good critical thinking and problem solving skills" ->
  skills: ["Critical Thinking", "Problem Solving"], certifications: []
  (these are competencies, not formal credentials — NEVER put them under
  certifications no matter how the sentence is phrased)

Goals statement:
\"\"\"{goals_text}\"\"\"

Return ONLY a valid JSON object with exactly these keys:
- skills: list of strings (technical skills or competencies explicitly
  already held, normalised to standard names — e.g. "ML" -> "Machine Learning")
- certifications: list of strings (formal named credentials explicitly
  already held — must have a real issuing body, never a general skill)

Return only the JSON object. No explanation, no markdown.
"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0
        )
        raw = response.choices[0].message.content.strip()
        result = json.loads(raw)
        return {
            "skills": result.get("skills", []) or [],
            "certifications": result.get("certifications", []) or []
        }
    except Exception as e:
        print(f"[ProfileAgent] extract_held_items_from_goals failed, skipping: {e}")
        return {"skills": [], "certifications": []}


if __name__ == "__main__":
    test_inputs = [
        """
        I am a final year Computer Science student. I know Python, SQL, and Excel.
        I want to become a Data Analyst.
        """,
        """
        I am a Mechanical Engineer with 5 years of experience.
        I have skills in risk assessment, Linux basics, and project management.
        I want to transition into Cybersecurity Analyst.
        """,
        """
        I recently graduated with a degree in IT. I know Python, Java, Git,
        REST APIs, and some SQL basics. I want to be a Software Developer.
        """,
        """
        I have 8 years of experience as a Network Engineer, managing routers,
        switches, and enterprise VPNs. I want to move into Data Scientist.
        """
    ]

    for i, test in enumerate(test_inputs, 1):
        print(f"\n--- Test {i} ---")
        result = run_profile_agent(test)
        print(json.dumps(result, indent=2))