import pandas as pd
import json
import os


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.dirname(SCRIPT_DIR)          # .../backend
DATA_DIR    = os.path.join(BACKEND_DIR, "data")

INDEMAND_CSV = os.path.join(DATA_DIR, "onet_indemand_technologies_master.csv")
HOT_CSV      = os.path.join(DATA_DIR, "onet_hot_technologies_master.csv")
SKILLS_PATH  = os.path.join(DATA_DIR, "role_skills.json")

ESTIMATE_DEFAULT = 30

VERIFIED_ALIASES = {
    "sql":            "Structured query language SQL",
    "sql basics":     "Structured query language SQL",
    "java":           "Oracle Java",
    "aws":            "Amazon Web Services AWS software",
    "aws basics":     "Amazon Web Services AWS software",
    "azure":          "Microsoft Azure software",
    "firewalls":      "Firewall software",
    "terraform":      "IBM Terraform",
    "ansible":        "Ansible software",
    "jira":           "Atlassian JIRA",
    "bgp":            "Border Gateway Protocol BGP",
    "bash scripting": "Bash",
}


def load_csv_frequencies() -> dict:
    """
    Returns { role_title: { csv_skill_name: frequency_int } } merged across
    BOTH O*NET source files (In-Demand + Hot Technologies). Where a skill
    appears in both files for the same role, the higher frequency is kept.
    """
    frames = []
    for path, label in [(INDEMAND_CSV, "In-Demand"), (HOT_CSV, "Hot")]:
        if os.path.exists(path):
            df = pd.read_csv(path, low_memory=False)
            df.columns = df.columns.str.strip()
            frames.append(df)
        else:
            print(f"  NOTE: {path} not found — skipping ({label}).")

    if not frames:
        raise FileNotFoundError(
            "Neither O*NET CSV found. This script needs at least one of "
            f"{INDEMAND_CSV} or {HOT_CSV}."
        )

    combined = pd.concat(frames, ignore_index=True)

    by_role = {}
    for title in combined["ICT_Role"].unique():
        sub = combined[combined["ICT_Role"] == title]
        role_map = {}
        for _, row in sub.iterrows():
            name = str(row["Technology_Skill"]).strip()
            raw = row["Frequency_Percentage"]
            if pd.isna(raw) or not name:
                continue
            try:
                freq = int(float(raw))
            except (ValueError, TypeError):
                continue
            # keep the higher frequency if the skill appears in both files
            if name not in role_map or freq > role_map[name]:
                role_map[name] = freq
        by_role[title] = role_map
    return by_role


def find_real_frequency(curated_skill: str, csv_map: dict):
    """
    Returns (frequency, source_label, matched_csv_name) using STRICT matching
    only — exact normalized match or a hand-verified alias. Returns
    (None, None, None) if no honest match exists.
    """
    cn = curated_skill.lower().strip()

    # 1. Exact match against a raw CSV skill name
    for csv_name, freq in csv_map.items():
        if csv_name.lower().strip() == cn:
            return freq, "onet-exact", csv_name

    # 2. Hand-verified alias
    if cn in VERIFIED_ALIASES:
        target = VERIFIED_ALIASES[cn]
        if target in csv_map:
            return csv_map[target], "onet-alias", target

    return None, None, None


def enrich():
    print("=" * 60)
    print("Enriching role_skills.json with REAL O*NET frequencies")
    print("=" * 60)

    csv_freqs = load_csv_frequencies()

    with open(SKILLS_PATH, encoding="utf-8") as f:
        data = json.load(f)

    total_real = 0
    total_est  = 0

    for role in data.get("roles", []):
        title = role["title"]
        csv_map = csv_freqs.get(title, {})
        skills = role.get("required_skills", []) + role.get("advanced_skills", [])

        skill_frequency = {}
        skill_frequency_provenance = {}

        for skill in skills:
            freq, source, matched_name = find_real_frequency(skill, csv_map)
            if freq is not None:
                skill_frequency[skill] = freq
                skill_frequency_provenance[skill] = {
                    "value_source": source,            # onet-exact | onet-alias
                    "onet_skill":   matched_name,
                    "onet_files":   "In-Demand + Hot Technologies",
                    "data_period":  "Jul 2024 - Jun 2025"
                }
                total_real += 1
            else:
                skill_frequency[skill] = ESTIMATE_DEFAULT
                skill_frequency_provenance[skill] = {
                    "value_source": "expert-estimate",
                    "onet_skill":   None,
                    "note":         "curated competency with no direct O*NET technology match"
                }
                total_est += 1

        role["skill_frequency"] = skill_frequency
        role["skill_frequency_provenance"] = skill_frequency_provenance

        real_in_role = sum(
            1 for p in skill_frequency_provenance.values()
            if p["value_source"].startswith("onet")
        )
        print(f"  {title:<22} {real_in_role}/{len(skills)} real O*NET frequencies")

    # Honest top-level note so the provenance is discoverable in the file itself
    data.setdefault("metadata", {})
    data["metadata"]["frequency_basis"] = (
        "Per-skill: O*NET In-Demand Technologies frequency where a verified "
        "match exists (see skill_frequency_provenance), otherwise an "
        "expert-estimated default. Real vs estimated is recorded per skill."
    )
    data["metadata"]["frequency_real_count"]      = total_real
    data["metadata"]["frequency_estimated_count"] = total_est

    with open(SKILLS_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print()
    print(f"  TOTAL: {total_real} real O*NET, {total_est} expert-estimated")
    print(f"  Saved: {SKILLS_PATH}")
    print()
    print("  Every frequency now carries provenance in")
    print("  role['skill_frequency_provenance'][skill]['value_source'].")


if __name__ == "__main__":
    enrich()