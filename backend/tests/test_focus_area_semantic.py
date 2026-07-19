"""
test_focus_area_semantic.py

Tests the semantic (embedding-based) focus-area matching in
roadmap_agent.py, which catches paraphrased focus statements a substring
check could never recognise (e.g. "securing cloud infrastructure" instead
of the literal skill name "Cloud Security").

IMPORTANT: this must be run in an environment with real network access
to huggingface.co (i.e. your own backend environment, the same one
skill_gap_agent.py already successfully uses this model in) -- it cannot
be run inside a sandboxed environment without that access, which is
exactly why this couldn't be verified directly during development and is
left for you to run and report back on.

This script does NOT re-test the reordering logic itself (already proven
correct with a simulated match set) -- it specifically tests whether the
REAL model, at whatever threshold roadmap_agent.py currently uses
(imported directly, never hardcoded here), produces sensible similarity
scores: high enough for genuine paraphrases, low enough to avoid false
positives on unrelated skills.

Usage:
    python test_focus_area_semantic.py
"""

import sys
import os
from sentence_transformers import SentenceTransformer, util

# Imports the real threshold directly from roadmap_agent.py rather than
# duplicating it as a local constant, so this test always reflects
# whatever the actual code currently uses.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agents.roadmap_agent import FOCUS_AREA_SIMILARITY_THRESHOLD as THRESHOLD

# Each case: (goals_text, skill_name, expected_match: bool, note)
CASES = [
    # --- Should match: genuine paraphrases, no literal word overlap ---
    ("I want to focus on securing cloud infrastructure", "Cloud Security", True,
     "paraphrase -- no literal 'Cloud Security' text present"),
    ("I'm most interested in detecting and responding to security incidents", "Incident Response", True,
     "paraphrase -- 'Incident Response' not stated literally"),
    ("I want to get better at protecting networks from attacks", "Network Security", True,
     "paraphrase"),

    # --- Should match: exact or near-exact wording (sanity check the old cases still work) ---
    ("I want to focus on Cloud Security specifically", "Cloud Security", True,
     "exact literal match -- should trivially still work"),

    # --- Should NOT match: unrelated skill ---
    ("I want to focus on securing cloud infrastructure", "Digital Forensics", False,
     "unrelated skill -- must NOT false-positive"),
    ("I want to get better at Python programming", "SIEM tools", False,
     "unrelated skill from a different sub-domain"),

    # --- Ambiguous / borderline: worth seeing the real score even without a hard pass/fail ---
    ("I want to move into a leadership role eventually", "Critical Thinking", None,
     "borderline -- soft skill, genuinely unclear if this should match"),
]


def main():
    print(f"Loading all-MiniLM-L6-v2 (requires network access to huggingface.co)...")
    model = SentenceTransformer('all-MiniLM-L6-v2')
    print(f"Testing at threshold = {THRESHOLD}\n")
    print(f"{'Goals text':<55} {'Skill':<20} {'Score':>7}  {'Expected':<10} {'Result'}")
    print("-" * 110)

    results = []
    for goals_text, skill, expected, note in CASES:
        goals_emb = model.encode(goals_text, convert_to_tensor=True)
        skill_emb = model.encode(skill, convert_to_tensor=True)
        score = float(util.cos_sim(goals_emb, skill_emb)[0][0])
        matched = score >= THRESHOLD

        if expected is None:
            outcome = "N/A (borderline)"
        elif matched == expected:
            outcome = "PASS"
        else:
            outcome = "FAIL"

        results.append(outcome)
        goals_short = (goals_text[:52] + "...") if len(goals_text) > 55 else goals_text
        print(f"{goals_short:<55} {skill:<20} {score:>7.3f}  "
              f"{str(expected):<10} {outcome}   ({note})")

    print("\n" + "=" * 70)
    passed = results.count("PASS")
    failed = results.count("FAIL")
    borderline = results.count("N/A (borderline)")
    print(f"PASS: {passed}, FAIL: {failed}, borderline (no expectation): {borderline}")

    if failed > 0:
        print(f"\n{failed} case(s) failed at threshold={THRESHOLD}. Consider:")
        print("  - If a genuine paraphrase scored BELOW threshold: lower the threshold,")
        print("    or check if all-MiniLM-L6-v2 genuinely struggles with this phrasing.")
        print("  - If an unrelated skill scored ABOVE threshold: raise the threshold,")
        print("    since false positives (wrong skill emphasised) are arguably worse")
        print("    than false negatives (focus area simply not detected).")
    else:
        print(f"\nAll clear-cut cases passed at threshold={THRESHOLD}.")
        print("Review the borderline case's actual score to decide if it should count.")


if __name__ == "__main__":
    main()