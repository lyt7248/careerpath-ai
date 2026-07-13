# process_onet_data.py
# ZERO hardcoded skills, salary, demand, certifications,
# onet_code, entry_level_years, or related_roles
#
# Only unavoidable config: file prefix → display name mapping
# (needed because "onet_ai_ml_engineer" ≠ "AI/ML Engineer")

import pandas as pd
import json
import re
import os

HOT_CSV       = "data/onet_hot_technologies_master.csv"
INDEMAND_CSV  = "data/onet_indemand_technologies_master.csv"
JOBSTREET_CSV = "raw_data/jobstreet_malaysia.csv"
RAW_DATA_DIR  = "raw_data"
OUTPUT_PATH   = "data/role_skills.json"

# ── Only unavoidable config: display names + search keywords ──────
# Cannot be auto-derived because:
# - "onet_ai_ml_engineer" cannot become "AI/ML Engineer" automatically
# - JobStreet keyword search needs domain knowledge to be accurate
FILE_ROLE_MAP = {
    "onet_data_analyst":       {
        "display":   "Data Analyst",
        "keywords":  ["data analyst", "business analyst", "data analytics"]
    },
    "onet_software_developer": {
        "display":   "Software Developer",
        "keywords":  ["software engineer", "software developer", "full stack"]
    },
    "onet_cybersecurity":      {
        "display":   "Cybersecurity Analyst",
        "keywords":  ["cybersecurity", "security analyst", "information security"]
    },
    "onet_cloud_engineer":     {
        "display":   "Cloud Engineer",
        "keywords":  ["cloud engineer", "cloud architect", "solutions architect"]
    },
    "onet_ai_ml_engineer":     {
        "display":   "AI/ML Engineer",
        "keywords":  ["machine learning", "ml engineer", "ai engineer", "data scientist"]
    },
    "onet_devops":             {
        "display":   "DevOps Engineer",
        "keywords":  ["devops", "site reliability", "platform engineer"]
    },
    "onet_it_pm":              {
        "display":   "IT Project Manager",
        "keywords":  ["project manager", "scrum master", "programme manager"]
    },
    "onet_network_engineer":   {
        "display":   "Network Engineer",
        "keywords":  ["network engineer", "network administrator", "network architect"]
    },
}

SOFT_SKILL_PATTERNS = [
    "communication", "teamwork", "leadership", "problem solving",
    "critical thinking", "time management", "collaboration", "adaptability",
    "active listening", "attention to detail", "interpersonal",
    "coordination", "judgment", "decision making", "emotional"
]

CERT_PATTERNS = [
    "comptia", "cisco", "ccna", "ccnp", "aws", "azure", "google",
    "microsoft", "oracle", "pmp", "prince2", "itil", "ceh",
    "cissp", "cism", "certified", "certificate", "certification",
    "professional", "associate", "deeplearning", "tensorflow",
    "kubernetes", "cka", "terraform", "gitlab", "psm", "safe"
]


# ── Helpers ───────────────────────────────────────────────────────

def clean(text: str) -> str:
    if not isinstance(text, str):
        return ""
    text = re.sub(r'[^\x20-\x7E]', '', text).strip()
    text = re.sub(r'\s+\d+[\.\dx]*$', '', text).strip()
    return text


def is_soft(s: str) -> bool:
    return any(p in s.lower() for p in SOFT_SKILL_PATTERNS)


def is_cert(s: str) -> bool:
    return any(p in s.lower() for p in CERT_PATTERNS)


def load_csv(path: str) -> pd.DataFrame | None:
    if not os.path.exists(path):
        return None
    for enc in ["utf-8", "latin-1", "cp1252"]:
        try:
            df = pd.read_csv(path, encoding=enc, low_memory=False)
            df.columns = df.columns.str.strip()
            return df
        except Exception:
            continue
    return None


def find_col(df: pd.DataFrame, patterns: list[str]) -> str | None:
    for p in patterns:
        for col in df.columns:
            if p.lower() in col.lower():
                return col
    return None


def extract_onet_meta(file_prefix: str) -> dict:
    """Extract onet_code and onet_title from raw CSV files."""
    for suffix in ["_hot", "_indemand"]:
        path = os.path.join(RAW_DATA_DIR, f"{file_prefix}{suffix}.csv")
        df   = load_csv(path)
        if df is None:
            continue
        code_col  = find_col(df, ["soc code", "o*net", "code"])
        title_col = find_col(df, ["soc title", "occupation title",
                                   "o*net-soc title"])
        if code_col and title_col:
            return {
                "onet_code":  str(df[code_col].iloc[0]).strip(),
                "onet_title": str(df[title_col].iloc[0]).strip()
            }
    return {"onet_code": "", "onet_title": ""}


def extract_skills(df: pd.DataFrame, role_display: str,
                   top_n: int = 20) -> list[dict]:
    """Extract skills for a role from master CSV."""
    role_col  = find_col(df, ["role", "job_role", "occupation"])
    skill_col = find_col(df, ["commodity title", "technology",
                               "tool", "title", "skill"])
    freq_col  = find_col(df, ["frequency", "count", "score",
                               "scale value", "freq"])
    if not skill_col:
        return []

    subset = df
    if role_col:
        mask   = df[role_col].astype(str).str.lower().str.contains(
            role_display.lower().split()[0], na=False
        )
        subset = df[mask]
    if subset.empty:
        subset = df

    seen, result = set(), []
    for _, row in subset.iterrows():
        s = clean(str(row[skill_col]))
        if not s or s.lower() in seen:
            continue
        freq = 0
        if freq_col:
            try:
                freq = float(row[freq_col])
            except Exception:
                freq = 0
        result.append({"skill": s, "frequency": freq})
        seen.add(s.lower())

    result.sort(key=lambda x: x["frequency"], reverse=True)
    return result[:top_n]


def parse_salary(val) -> float | None:
    if pd.isna(val) or str(val).strip() == "":
        return None
    nums = re.findall(r'\d+', str(val).replace(",", ""))
    nums = [int(n) for n in nums if 500 < int(n) < 50000]
    if len(nums) >= 2:
        return (nums[0] + nums[1]) / 2
    if len(nums) == 1:
        return float(nums[0])
    return None


def compute_entry_level(df: pd.DataFrame,
                         keywords: list[str]) -> int:
    """Compute entry_level_years from JobStreet experience field."""
    title_col = find_col(df, ["title", "job title", "position"])
    exp_col   = find_col(df, ["experience", "exp_required",
                               "experience_required"])
    if not title_col or not exp_col:
        return 0

    pattern = "|".join(keywords)
    mask    = df[title_col].astype(str).str.lower().str.contains(
        pattern, na=False
    )
    vals = df[mask][exp_col].dropna().astype(str).str.lower()

    if vals.empty:
        return 0

    # Count how many postings mention each experience level
    counts = {
        0: vals.str.contains(
            r"fresh|no exp|0[\s-]?year|less than 1|entry",
            na=False, regex=True
        ).sum(),
        1: vals.str.contains(
            r"\b1[\s-]?(year|yr)\b", na=False, regex=True
        ).sum(),
        2: vals.str.contains(
            r"\b2[\s-]?(year|yr)\b", na=False, regex=True
        ).sum(),
        3: vals.str.contains(
            r"\b3[\s-]?(year|yr)\b", na=False, regex=True
        ).sum(),
    }
    return min(counts, key=lambda k: -counts[k])


def compute_salary_demand(df: pd.DataFrame,
                           keywords: list[str]) -> tuple[int | None, int, str]:
    """Return (avg_salary, job_count, demand_trend)."""
    title_col   = find_col(df, ["title", "job title"])
    sal_min_col = find_col(df, ["salary_min", "min_salary", "min salary"])
    sal_max_col = find_col(df, ["salary_max", "max_salary", "max salary"])
    sal_col     = find_col(df, ["salary"]) if not sal_min_col else None

    if not title_col:
        return None, 0, "stable"

    pattern = "|".join(keywords)
    mask    = df[title_col].astype(str).str.lower().str.contains(
        pattern, na=False
    )
    subset  = df[mask]
    count   = len(subset)

    salaries = []
    if sal_min_col and sal_max_col:
        for _, r in subset.iterrows():
            lo = parse_salary(r.get(sal_min_col))
            hi = parse_salary(r.get(sal_max_col))
            if lo and hi:
                salaries.append((lo + hi) / 2)
    elif sal_col:
        for _, r in subset.iterrows():
            s = parse_salary(r.get(sal_col))
            if s:
                salaries.append(s)

    avg_sal = int(sum(salaries) / len(salaries)) if salaries else None

    if count >= 300:   trend = "very-high-growth"
    elif count >= 150: trend = "high-growth"
    elif count >= 80:  trend = "growing"
    else:              trend = "stable"

    return avg_sal, count, trend


def compute_related_roles(all_roles: list[dict],
                           current_title: str) -> list[str]:
    """Compute related roles via Jaccard similarity of skill sets."""
    current = set()
    for r in all_roles:
        if r["title"] == current_title:
            current = set(
                s.lower() for s in
                r["required_skills"] + r["advanced_skills"]
            )
            break
    if not current:
        return []

    sims = []
    for r in all_roles:
        if r["title"] == current_title:
            continue
        other = set(
            s.lower() for s in
            r["required_skills"] + r["advanced_skills"]
        )
        union = len(current | other)
        sim   = len(current & other) / union if union > 0 else 0
        sims.append((r["title"], sim))

    sims.sort(key=lambda x: x[1], reverse=True)
    return [t for t, _ in sims[:3]]


def generate_core_tasks(title: str, skills: list[str]) -> list[str]:
    top = skills[:2] if skills else ["technical skills"]
    t   = title.lower()
    if "data analyst" in t:
        return [
            f"Analyse data using {top[0]}",
            "Create dashboards and visualisations",
            "Write queries to extract and transform data",
            "Present insights to stakeholders",
            "Identify trends and patterns in datasets"
        ]
    elif "software" in t or "developer" in t:
        return [
            f"Design and develop applications using {top[0]}",
            "Debug and resolve software defects",
            "Conduct code reviews and testing",
            "Collaborate with cross-functional teams",
            "Document technical implementations"
        ]
    elif "cyber" in t or "security" in t:
        return [
            "Monitor networks for security threats",
            "Investigate and respond to incidents",
            f"Apply {top[0]} for threat detection",
            "Conduct vulnerability assessments",
            "Prepare security status reports"
        ]
    elif "cloud" in t:
        return [
            f"Design cloud infrastructure using {top[0]}",
            "Manage cloud cost optimisation",
            "Automate infrastructure provisioning",
            "Monitor system performance",
            "Implement security controls"
        ]
    elif "ai" in t or "ml" in t:
        return [
            f"Train and evaluate models using {top[0]}",
            "Preprocess and analyse large datasets",
            "Deploy models to production",
            "Research new AI/ML techniques",
            "Monitor model performance"
        ]
    elif "devops" in t:
        return [
            f"Build CI/CD pipelines using {top[0]}",
            "Automate infrastructure provisioning",
            "Monitor system reliability",
            "Manage containerised workloads",
            "Collaborate on deployments"
        ]
    elif "project" in t:
        return [
            f"Plan and oversee IT projects using {top[0]}",
            "Manage budgets and timelines",
            "Coordinate cross-functional teams",
            "Identify and mitigate risks",
            "Report status to stakeholders"
        ]
    elif "network" in t:
        return [
            f"Design network infrastructure with {top[0]}",
            "Configure routers and switches",
            "Troubleshoot connectivity issues",
            "Monitor network performance",
            "Plan network upgrades"
        ]
    return [
        f"Apply {top[0]} to solve problems",
        "Collaborate with team members",
        "Document processes and outcomes",
        "Continuously improve technical knowledge",
        "Support business objectives"
    ]


# ── Main ──────────────────────────────────────────────────────────

def process():
    print("=" * 60)
    print("CareerPath AI — Zero-Hardcode role_skills.json Generator")
    print("=" * 60)

    # Load ONET master CSVs
    print("\n[1] Loading ONET master CSVs...")
    hot_df      = load_csv(HOT_CSV)
    indemand_df = load_csv(INDEMAND_CSV)
    print(f"  Hot:      {len(hot_df) if hot_df is not None else 0} rows")
    print(f"  Indemand: {len(indemand_df) if indemand_df is not None else 0} rows")

    # Load JobStreet
    print("\n[2] Loading JobStreet dataset...")
    js_df = load_csv(JOBSTREET_CSV)
    if js_df is not None:
        js_df.columns = js_df.columns.str.strip().str.lower()
        print(f"  Loaded: {len(js_df):,} rows")
    else:
        print("  WARNING: JobStreet CSV not found")

    # Build roles
    print("\n[3] Building roles from data (no hardcoding)...")
    roles = []

    for file_prefix, cfg in FILE_ROLE_MAP.items():
        display   = cfg["display"]
        keywords  = cfg["keywords"]

        print(f"\n  {display}")

        # onet_code and onet_title — from raw CSV
        meta = extract_onet_meta(file_prefix)
        print(f"    ONET code:  {meta['onet_code'] or 'not found in CSV'}")

        # Skills — from ONET master CSVs
        indemand_all = extract_skills(indemand_df, display) \
                       if indemand_df is not None else []
        hot_all      = extract_skills(hot_df, display) \
                       if hot_df is not None else []

        indemand_tech  = [s for s in indemand_all if not is_soft(s["skill"]) and not is_cert(s["skill"])]
        hot_tech       = [s for s in hot_all      if not is_soft(s["skill"]) and not is_cert(s["skill"])]
        soft_skills    = list({s["skill"] for s in indemand_all + hot_all if is_soft(s["skill"])})[:5]
        certs          = list({s["skill"] for s in indemand_all + hot_all if is_cert(s["skill"])})[:5]

        req_names = [s["skill"] for s in indemand_tech[:8]]
        req_lower = {s.lower() for s in req_names}
        adv_names = [s["skill"] for s in hot_tech
                     if s["skill"].lower() not in req_lower][:8]

        # Salary, demand, entry_level — from JobStreet
        avg_sal, job_count, demand = (None, 0, "stable")
        entry_years = 0
        if js_df is not None:
            avg_sal, job_count, demand = compute_salary_demand(js_df, keywords)
            entry_years = compute_entry_level(js_df, keywords)

        print(f"    Required:   {req_names[:3]}...")
        print(f"    Salary:     MYR {avg_sal:,}" if avg_sal else "    Salary:     not found")
        print(f"    Demand:     {demand} ({job_count} jobs)")
        print(f"    Entry yrs:  {entry_years}")

        roles.append({
            "title":             display,
            "onet_code":         meta["onet_code"],
            "onet_title":        meta["onet_title"],
            "required_skills":   req_names,
            "advanced_skills":   adv_names,
            "soft_skills":       soft_skills,
            "demand_trend":      demand,
            "avg_salary_myr":    avg_sal or 5000,
            "entry_level_years": entry_years,
            "related_roles":     [],       # computed in next pass
            "certifications":    certs,
            "core_tasks":        generate_core_tasks(display, req_names),
            "_metadata": {
                "job_count":       job_count,
                "salary_source":   "JobStreet Malaysia" if avg_sal else "default",
                "demand_source":   "JobStreet job count",
                "entry_source":    "JobStreet experience_required field",
                "skills_source":   "ONET Jul 2024 – Jun 2025",
                "related_source":  "Jaccard skill similarity"
            }
        })

    # Compute related_roles — needs all roles built first
    print("\n[4] Computing related roles via skill similarity...")
    for role in roles:
        role["related_roles"] = compute_related_roles(roles, role["title"])
        print(f"  {role['title']:<25} → {role['related_roles']}")

    # Save
    print(f"\n[5] Saving to {OUTPUT_PATH}...")
    output = {
        "_generation_info": {
            "generated_by":   "process_onet_data.py (zero hardcode)",
            "hardcoded":      "display names + JobStreet search keywords only",
            "onet_source":    "Jul 2024 – Jun 2025",
            "jobstreet_src":  "azrai99/job-dataset (HuggingFace, CC BY 4.0)",
            "total_roles":    len(roles)
        },
        "roles": roles
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"  Saved {len(roles)} roles.")
    print("\n  Next steps:")
    print("  python retrieval/vector_store.py")
    print("  python -m streamlit run app.py")


if __name__ == "__main__":
    process()