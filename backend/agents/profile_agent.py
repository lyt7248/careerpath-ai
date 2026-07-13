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
- experience_years: integer (years of work experience, use 0 if student
  or not mentioned)
- experience_relevant: boolean (true if the stated years of experience
  are in an ICT/tech-related role that reasonably builds toward the
  target role; false if the experience is in an unrelated field — e.g.
  Marketing, Sales, Mechanical Engineering, Teaching. When false, this
  flags that the person is a career changer starting the ICT-specific
  learning curve close to zero, despite having years of work experience
  elsewhere. Judge this by comparing current_role against target_role,
  not from the number of years alone — e.g. "3 years as a Marketing
  Executive" moving into "Data Analyst" is false; "3 years as a Junior
  Developer" moving into "Software Developer" is true.)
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
            "certifications": [],
            "education": "Not specified"
        }

    return profile


def extract_held_items_from_goals(goals_text: str) -> dict:
    """
    The main extraction (run_profile_agent above) only ever sees the
    structured onboarding sentence — it never sees the free-text goals
    someone types on the Update Goals page. That means stating "I already
    have CompTIA Security+" or "I already know Python" in the goals box
    was previously invisible to the rest of the system: it never reached
    current_skills or certifications, so Skill Gap could never reflect it.

    This is a SEPARATE, narrowly-scoped call (not folded into the main
    extraction) specifically so it can't destabilize target_role/current_role
    parsing — goals text is often phrased aspirationally ("I want to learn
    X", "working toward Y"), and mixing that into the main extraction risks
    the model picking up aspirational skills as if they were already held.
    This call is deliberately conservative: it must ONLY return things
    explicitly stated as already held, never things wanted/planned/in-progress.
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
        """
    ]

    for i, test in enumerate(test_inputs, 1):
        print(f"\n--- Test {i} ---")
        result = run_profile_agent(test)
        print(json.dumps(result, indent=2))