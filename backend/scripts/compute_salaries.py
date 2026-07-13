# scripts/compute_salaries.py
# Computes avg salary per ICT role from JobStreet dataset

import pandas as pd
import json
import re

INPUT_CSV   = "raw_data/jobstreet_malaysia.csv"
SKILLS_PATH = "data/role_skills.json"

ROLE_KEYWORDS = {
    "Data Analyst":      ["data analyst", "business analyst", "data analytics"],
    "Software Developer":["software engineer", "software developer", "backend", "fullstack"],
    "Cybersecurity":     ["cybersecurity", "security analyst", "information security"],
    "Cloud Engineer":    ["cloud engineer", "devops", "cloud architect", "sre"],
    "AI/ML Engineer":    ["machine learning", "ai engineer", "data scientist", "ml engineer"],
    "IT Project Manager":["it project manager", "project manager", "scrum master"],
    "Network Engineer":  ["network engineer", "network administrator", "system administrator"],
}

def parse_salary(val):
    if not isinstance(val, str) or val.strip() == "":
        return None, None
    nums = re.findall(r'\d+[\d,]*', val.replace(",", ""))
    nums = [int(n) for n in nums if n]
    if len(nums) >= 2:
        return nums[0], nums[1]
    if len(nums) == 1:
        return nums[0], nums[0]
    return None, None

df = pd.read_csv(INPUT_CSV, encoding="latin-1")
df.columns = df.columns.str.strip().str.lower()

title_col  = next(c for c in df.columns if "title" in c)
salary_col = next((c for c in df.columns if "salary" in c), None)

results = {}
for role, keywords in ROLE_KEYWORDS.items():
    mask = df[title_col].str.lower().str.contains(
        "|".join(keywords), na=False
    )
    subset = df[mask]

    salaries = []
    if salary_col:
        for val in subset[salary_col].dropna():
            lo, hi = parse_salary(str(val))
            if lo and hi and lo > 500 and hi < 50000:
                salaries.append((lo + hi) / 2)

    avg = int(sum(salaries) / len(salaries)) if salaries else None
    results[role] = {
        "job_count":    int(len(subset)),
        "avg_salary":   avg,
        "salary_range": f"MYR {min(salaries):,.0f} – {max(salaries):,.0f}"
                        if salaries else "N/A"
    }
    print(f"{role}: {len(subset)} jobs, avg MYR {avg:,}" if avg else
          f"{role}: {len(subset)} jobs, no salary data")

# Update role_skills.json
with open(SKILLS_PATH, encoding="utf-8") as f:
    role_data = json.load(f)

for role in role_data.get("roles", []):
    title = role["title"]
    if title in results and results[title]["avg_salary"]:
        role["avg_salary_myr"] = results[title]["avg_salary"]
        print(f"Updated {title}: MYR {results[title]['avg_salary']:,}")

with open(SKILLS_PATH, "w", encoding="utf-8") as f:
    json.dump(role_data, f, indent=2)

print("\nrole_skills.json updated with real salary data.")

# Count job postings per role to derive demand trend

def compute_demand_trend(job_count: int) -> str:
    if job_count >= 300:
        return "very-high-growth"
    elif job_count >= 150:
        return "high-growth"
    elif job_count >= 80:
        return "growing"
    elif job_count >= 30:
        return "stable"
    else:
        return "declining"

# In process():
for role, data in results.items():
    trend = compute_demand_trend(data["job_count"])
    results[role]["demand_trend"] = trend
    print(f"{role}: {data['job_count']} jobs → {trend}")

# Update role_skills.json
for role in role_data.get("roles", []):
    title = role["title"]
    if title in results:
        if results[title]["avg_salary"]:
            role["avg_salary_myr"] = results[title]["avg_salary"]
        role["demand_trend"] = results[title]["demand_trend"]