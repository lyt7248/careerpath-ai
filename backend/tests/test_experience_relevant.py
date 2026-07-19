"""
test_experience_relevant.py

Tests background_relevance reliability in two parts:

PART 1 (original): free-text scenarios written directly, as someone might
type them in a resume or the older onboarding text box.

PART 2 (new): the EXACT input format Onboarding actually produces. Looking
at analyze.py, the structured fields collected on Onboarding Step 3 (one of
7 fixed current_role BUTTON LABELS, raw experience_years, free-text
education) are assembled into one sentence before being sent to
run_profile_agent(), e.g.:

    "I am a Working Professional (IT) with skills in Python, SQL.
     I have 3 years of experience. I want to become a Cloud Engineer.
     Education: Bachelor of Computer Science. Goals: ..."

None of the prompt's worked examples in profile_agent.py use these exact
7 button labels -- they all use specific job titles instead ("Marketing
Executive", "Network Engineer", etc.). This part specifically tests
whether the real button labels, especially the vaguest one ("Working
Professional (IT)", which names no specific specialization at all),
still produce sensible background_relevance judgements.

Usage:
    python test_experience_relevant.py
"""

from agents.profile_agent import run_profile_agent

# ============================================================
# PART 1 — free-text scenarios (unchanged from before)
# ============================================================
FREETEXT_CASES = [
    (
        "I have 3 years of experience as a Junior Data Analyst. "
        "I know SQL, Excel, and basic Power BI. I want to become a Data Analyst.",
        "high", "CLEAR HIGH: same role, natural progression"
    ),
    (
        "I have 5 years of experience as a Marketing Executive. "
        "I want to transition into Data Analyst.",
        "low", "CLEAR LOW: unrelated non-ICT field"
    ),
    (
        "I just finished my Bachelor's degree in Artificial Intelligence. "
        "I want to become an AI/ML Engineer.",
        "high", "KEY TEST: education IS the target specialization"
    ),
    (
        "I just finished my Bachelor's degree in Software Engineering. "
        "I want to become an AI/ML Engineer.",
        "medium", "KEY TEST: adjacent technical degree, NOT AI-specialized"
    ),
    (
        "I have 8 years of experience as a Network Engineer, managing routers, "
        "switches, and enterprise VPNs. I want to move into Data Scientist.",
        "low", "BORDERLINE ICT-TO-ICT: different specialization"
    ),
]

# ============================================================
# PART 2 — real onboarding button-label scenarios
# ============================================================
# Format matches analyze.py's actual assembled sentence exactly.
def build_onboarding_input(current_role, skills, years, target_role, education, goals=""):
    return (
        f"I am a {current_role} with skills in {skills or 'no skills yet'}. "
        f"I have {years} years of experience. "
        f"I want to become a {target_role}. "
        f"Education: {education}. "
        f"Goals: {goals}"
    )

ONBOARDING_CASES = [
    # (input_text, expected, category)
    (
        build_onboarding_input("Career Changer (Non-IT)", "Excel", 5, "Data Analyst", "Bachelor of Business Administration"),
        "low", "Real button label: Career Changer (Non-IT) -- label itself says Non-IT"
    ),
    (
        build_onboarding_input("Engineer (Non-Software)", "AutoCAD, MATLAB", 6, "Software Developer", "Bachelor of Mechanical Engineering"),
        "low", "Real button label: Engineer (Non-Software) -- explicit non-software qualifier"
    ),
    (
        build_onboarding_input("Business / Management", "Excel, Project Management", 4, "IT Project Manager", "Bachelor of Business Administration"),
        "medium", "Real button label: Business/Management -> IT Project Manager -- genuinely ambiguous, "
                  "project management skills transfer somewhat even without technical background"
    ),
    (
        build_onboarding_input("Computer Science / IT Student", "Python, Java", 0, "Data Analyst", "Bachelor of Computer Science (in progress)"),
        "medium", "COMMON REAL CASE: generic CS student, generic CS degree, target role not named "
                  "in either -- likely the single most frequent real onboarding case"
    ),
    (
        build_onboarding_input("Fresh Graduate (IT/CS)", "Python, SQL", 0, "Cybersecurity Analyst", "Bachelor of Computer Science, minor in Cybersecurity"),
        "high", "Fresh Graduate (IT/CS) with a SPECIFIC, target-matching minor in education -- "
                "tests whether education specificity can lift this above the generic CS case above"
    ),
    (
        build_onboarding_input("Working Professional (IT)", "Networking, Windows Server", 3, "Cloud Engineer", "Bachelor of Computer Science"),
        None, "CONCERNING CASE 1: 'Working Professional (IT)' names no specific specialization "
              "at all, and education is also generic -- no expected value set, this is an "
              "OBSERVATION test to see what GPT actually returns when given no specific signal"
    ),
    (
        build_onboarding_input("Working Professional (IT)", "AWS, Azure, Terraform", 3, "Cloud Engineer", "Bachelor of Computer Science"),
        "high", "CONCERNING CASE 2: same vague role label as above, but current_skills now "
                "clearly cloud-specific -- tests whether skills can rescue an otherwise-vague "
                "role label even though skills aren't part of the relevance instruction itself"
    ),
    (
        build_onboarding_input("Other", "Teaching, Public Speaking", 7, "Data Analyst", "Bachelor of Education"),
        "low", "Real button label: Other -- vaguest possible label, but education is clearly non-ICT"
    ),
]


def run_case(input_text):
    result = run_profile_agent(input_text)
    return result


def main():
    print("=" * 70)
    print("PART 1 — Free-text scenarios")
    print("=" * 70)
    correct = 0
    for i, (text, expected, category) in enumerate(FREETEXT_CASES, 1):
        result = run_case(text)
        actual = result.get("background_relevance")
        match = actual == expected
        correct += int(match)
        print(f"[{i}] {'PASS' if match else 'FAIL'} -- {category}")
        print(f"    current_role={result.get('current_role')!r}, expected={expected!r}, got={actual!r}")
    print(f"\nPart 1: {correct}/{len(FREETEXT_CASES)} correct\n")

    print("=" * 70)
    print("PART 2 — Real onboarding button-label scenarios")
    print("(exact input format Onboarding actually sends, per analyze.py)")
    print("=" * 70)
    correct2 = 0
    checked2 = 0
    for i, (text, expected, category) in enumerate(ONBOARDING_CASES, 1):
        result = run_case(text)
        actual = result.get("background_relevance")
        if expected is None:
            print(f"[{i}] OBSERVE -- {category}")
            print(f"    current_role={result.get('current_role')!r}, target_role={result.get('target_role')!r}")
            print(f"    got background_relevance={actual!r} (no expected value -- just observing)")
        else:
            checked2 += 1
            match = actual == expected
            correct2 += int(match)
            print(f"[{i}] {'PASS' if match else 'FAIL'} -- {category}")
            print(f"    current_role={result.get('current_role')!r}, target_role={result.get('target_role')!r}")
            print(f"    expected={expected!r}, got={actual!r}")
        print()

    print(f"Part 2 (scored cases only): {correct2}/{checked2} correct")
    print("\nPay special attention to the two 'Working Professional (IT)' cases above --")
    print("if CONCERNING CASE 1 (vague skills) and CONCERNING CASE 2 (specific cloud skills)")
    print("come back with the SAME background_relevance, that confirms the vague button label")
    print("combined with generic education gives GPT no real signal to work with, and this")
    print("would need a follow-up fix (e.g. also passing current_skills into the relevance")
    print("judgement, not just current_role and education).")


if __name__ == "__main__":
    main()