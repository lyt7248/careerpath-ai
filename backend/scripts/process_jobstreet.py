# JobStreet Malaysia Dataset Preprocessor
# Input: raw_data/jobstreet_malaysia.csv (59,306 rows)
# Output: data/ict_jobs.json (ICT jobs only, structured)
# Source: azrai99/job-dataset (Hugging Face)

import pandas as pd
import json
import re
import os

INPUT_PATH = "raw_data/jobstreet_malaysia.csv"
OUTPUT_PATH = "data/ict_jobs.json"

# --- Role mapping keywords ---
ROLE_KEYWORDS = {
    "Data Analyst": [
        "data analyst", "business analyst", "bi analyst",
        "business intelligence analyst", "analytics analyst",
        "reporting analyst", "data reporting", "operations analyst",
        "insights analyst", "analysis analyst"
    ],
    "Software Developer": [
        "software developer", "software engineer", "web developer",
        "full stack", "fullstack", "backend developer", "frontend developer",
        "mobile developer", "application developer", "programmer",
        "full-stack", "back-end", "front-end", "app developer",
        "system developer", "systems developer"
    ],
    "Cybersecurity Analyst": [
        "cybersecurity", "cyber security", "security analyst",
        "information security", "soc analyst", "security engineer",
        "penetration tester", "pen tester", "network security",
        "security operations", "infosec", "it security"
    ],
    "Cloud Engineer": [
        "cloud engineer", "cloud architect", "solutions architect",
        "aws engineer", "azure engineer", "gcp engineer",
        "cloud infrastructure", "cloud administrator",
        "cloud consultant", "cloud specialist"
    ],
    "AI/ML Engineer": [
        "machine learning", "ml engineer", "ai engineer",
        "data scientist", "deep learning", "nlp engineer",
        "computer vision", "artificial intelligence",
        "research scientist", "mlops"
    ],
    "DevOps Engineer": [
        "devops", "site reliability", "sre", "platform engineer",
        "infrastructure engineer", "build engineer",
        "release engineer", "devsecops", "systems engineer"
    ],
    "IT Project Manager": [
        "it project manager", "project manager", "programme manager",
        "scrum master", "product owner", "delivery manager",
        "it manager", "technology manager", "project lead",
        "it program manager"
    ],
    "Network Engineer": [
        "network engineer", "network administrator",
        "network architect", "network specialist",
        "systems administrator", "network analyst",
        "telecoms engineer", "telecom engineer",
        "noc engineer", "infrastructure engineer"
    ]
}

# --- Skills keyword list ---
SKILLS_DB = {
    "Python": ["python"],
    "SQL": ["sql", "mysql", "postgresql", "mssql", "oracle sql", "t-sql", "nosql", "sql server"],
    "Excel": ["excel", "microsoft excel", "ms excel", "spreadsheet", "google sheets"],
    "Power BI": ["power bi", "powerbi", "microsoft power bi", "power-bi"],
    "Tableau": ["tableau"],
    "Statistics": ["statistics", "statistical analysis", "statistical modelling", "spss", "hypothesis testing"],
    "Data Visualization": ["data visualization", "data visualisation", "visualization", "dashboard", "reporting"],
    "Machine Learning": ["machine learning", "ml model", "scikit-learn", "sklearn", "supervised learning", "unsupervised learning"],
    "Deep Learning": ["deep learning", "neural network", "cnn", "rnn", "lstm", "transformer model"],
    "TensorFlow": ["tensorflow", "keras"],
    "PyTorch": ["pytorch", "torch"],
    "R": ["r programming", "r language", "rstudio", "tidyverse", "ggplot"],
    "Apache Spark": ["apache spark", "pyspark", "spark"],
    "Snowflake": ["snowflake"],
    "dbt": ["dbt", "data build tool"],
    "Google Analytics": ["google analytics", "ga4", "google tag manager"],
    "SAS": ["sas analytics", "sas programming", "sas studio"],
    "NLP": ["nlp", "natural language processing", "text mining", "text analytics"],
    "Computer Vision": ["computer vision", "image recognition", "image processing", "opencv"],
    "MLOps": ["mlops", "ml pipeline", "model deployment", "model monitoring"],
    "JavaScript": ["javascript", "js ", "es6", "typescript", "node.js", "nodejs"],
    "Java": ["java ", "spring boot", "spring framework", "java ee", "j2ee"],
    "React": ["react", "reactjs", "react.js", "next.js", "nextjs"],
    "Node.js": ["node.js", "nodejs", "express.js", "expressjs"],
    "TypeScript": ["typescript", " ts "],
    "Docker": ["docker", "containerization", "container management"],
    "Kubernetes": ["kubernetes", "k8s", "container orchestration"],
    "AWS": ["aws", "amazon web services", "amazon cloud", "ec2", "s3 ", "lambda", "cloud formation"],
    "Azure": ["azure", "microsoft azure", "azure devops", "azure cloud"],
    "Git": ["git ", "github", "gitlab", "version control", "source control", "bitbucket"],
    "CI/CD": ["ci/cd", "cicd", "continuous integration", "continuous deployment", "jenkins", "github actions", "gitlab ci", "bamboo"],
    "REST APIs": ["rest api", "restful", "api development", "api integration", "web service", "soap"],
    "Linux": ["linux", "ubuntu", "centos", "unix", "bash scripting", "shell scripting", "command line"],
    "Network Security": ["network security", "cybersecurity", "cyber security", "information security", "infosec"],
    "SIEM tools": ["siem", "splunk", "qradar", "arcsight", "microsoft sentinel"],
    "Incident Response": ["incident response", "incident management", "security incident", "threat response"],
    "Risk Assessment": ["risk assessment", "risk management", "risk analysis", "risk mitigation", "iso 27001"],
    "Firewalls": ["firewall", "palo alto", "fortinet", "cisco asa", "checkpoint"],
    "Penetration Testing": ["penetration testing", "pen testing", "ethical hacking", "vulnerability assessment", "vapt"],
    "Cloud Security": ["cloud security", "aws security", "azure security", "devsecops"],
    "SOC operations": ["soc", "security operations centre", "security operations center", "noc"],
    "Threat Intelligence": ["threat intelligence", "threat hunting", "cyber threat", "threat analysis"],
    "Digital Forensics": ["digital forensics", "forensic analysis", "forensic investigation", "edr"],
    "Infrastructure as Code": ["infrastructure as code", "iac", "terraform", "cloudformation", "pulumi"],
    "Terraform": ["terraform", "hashicorp"],
    "Ansible": ["ansible", "configuration management"],
    "Grafana": ["grafana", "monitoring dashboard"],
    "Prometheus": ["prometheus", "alertmanager"],
    "Agile": ["agile", "agile methodology", "agile framework", "kanban", "agile development"],
    "Scrum": ["scrum", "sprint planning", "sprint review", "scrum master", "daily standup"],
    "Jira": ["jira", "confluence", "atlassian", "trello"],
    "Project planning": ["project planning", "project management", "project coordination", "pmp", "prince2"],
    "Stakeholder management": ["stakeholder management", "stakeholder engagement", "stakeholder communication"],
    "Risk management": ["risk management", "risk assessment", "risk mitigation"],
    "Budget management": ["budget management", "budget planning", "cost management", "financial planning"],
    "TCP/IP": ["tcp/ip", "tcp ip", "networking protocols", "ipv4", "ipv6", "dhcp", "dns"],
    "Routing": ["routing", "bgp", "ospf", "eigrp", "static routing"],
    "Switching": ["switching", "vlan", "spanning tree", "stp", "layer 2"],
    "Cisco IOS": ["cisco", "cisco ios", "ccna", "ccnp", "cisco router"],
    "VPN": ["vpn", "virtual private network", "ssl vpn", "ipsec"],
    "Network troubleshooting": ["network troubleshooting", "network diagnosis", "wireshark", "packet analysis"],
    "BGP": ["bgp", "border gateway protocol"],
    "SD-WAN": ["sd-wan", "sdwan", "software defined networking", "sdn"],
    "OOP": ["oop", "object oriented", "object-oriented programming", "design patterns"],
    "Microservices": ["microservices", "microservice architecture", "service mesh", "api gateway"],
    "Data Preprocessing": ["data preprocessing", "data cleaning", "data wrangling", "etl", "data pipeline", "data engineering"],
    "Microsoft Office": ["microsoft office", "ms office", "word", "powerpoint", "outlook"],
    "Communication": ["communication skills", "presentation skills", "written communication", "verbal communication"],
    "Problem Solving": ["problem solving", "analytical thinking", "critical thinking", "troubleshooting"],
    "Teamwork": ["teamwork", "team player", "collaboration", "cross-functional"],
    "SAP": ["sap", "sap erp", "sap hana", "sap fi", "sap mm"],
    "Tableau": ["tableau", "tableau desktop", "tableau server"],
    "MongoDB": ["mongodb", "nosql database", "document database"],
    "PostgreSQL": ["postgresql", "postgres", "pg"],
    "Oracle": ["oracle database", "oracle db", "pl/sql"],
    "Cloud basics": ["cloud computing", "cloud platform", "cloud services", "iaas", "paas", "saas"],
    "Networking basics": ["network administration", "network infrastructure", "lan/wan", "lan ", "wan ", "tcp/ip networking", "network configuration", "network design"],
    "Bash scripting": ["bash", "shell script", "bash scripting", "powershell"],
    "Jenkins": ["jenkins", "hudson", "pipeline automation"],
    "Monitoring tools": ["monitoring", "nagios", "zabbix", "datadog", "new relic"],
    "Change management": ["change management", "organisational change", "change control"],
    "Program management": ["program management", "programme management", "portfolio management"]
}


def get_experience_level(experience_str: str) -> str:
    if not isinstance(experience_str, str):
        return "entry"
    exp_lower = experience_str.lower()
    if "not specified" in exp_lower or exp_lower == "":
        return "entry"
    numbers = re.findall(r'\d+', exp_lower)
    if not numbers:
        return "entry"
    min_exp = int(numbers[0])
    if min_exp == 0:
        return "entry"
    elif min_exp <= 2:
        return "junior"
    elif min_exp <= 5:
        return "mid"
    else:
        return "senior"


def get_seniority_from_title(title: str) -> str:
    title_lower = title.lower()
    if any(w in title_lower for w in ["senior", "lead", "head", "director", "vp", "chief", "principal", "master", "manager"]):
        return "senior"
    elif any(w in title_lower for w in ["junior", "entry", "graduate", "fresh", "intern", "trainee", "associate"]):
        return "entry"
    elif any(w in title_lower for w in ["mid", "intermediate", "ii", "iii"]):
        return "mid"
    else:
        return "junior"


def clean_text(text: str) -> str:
    if not isinstance(text, str):
        return ""
    # Remove all non-ASCII characters (encoding artifacts)
    text = re.sub(r'[^\x20-\x7E\n]', ' ', text)
    # Collapse multiple spaces
    text = re.sub(r'[ \t]+', ' ', text)
    # Collapse multiple newlines
    text = re.sub(r'\n{2,}', '\n', text)
    return text.strip()


def parse_salary(salary_str: str) -> tuple:
    if not isinstance(salary_str, str) or salary_str.strip() == "":
        return None, None
    cleaned = salary_str.replace("Â", "").replace(",", "")
    numbers = re.findall(r'\d+(?:\.\d+)?', cleaned)
    if len(numbers) >= 2:
        return int(float(numbers[0])), int(float(numbers[1]))
    elif len(numbers) == 1:
        val = int(float(numbers[0]))
        return val, val
    return None, None


def map_role_category(job_title: str) -> str:
    title_lower = job_title.lower()
    for role, keywords in ROLE_KEYWORDS.items():
        if any(kw in title_lower for kw in keywords):
            return role
    return None


def extract_skills(description: str) -> list:
    if not isinstance(description, str):
        return []
    desc_lower = description.lower()
    found_skills = []
    for skill_name, keywords in SKILLS_DB.items():
        if any(kw in desc_lower for kw in keywords):
            found_skills.append(skill_name)
    return found_skills


def parse_experience(description: str) -> str:
    if not isinstance(description, str):
        return "Not specified"
    patterns = [
        r'(\d+)\s*[-–]\s*(\d+)\s*years?\s*(?:of\s*)?experience',
        r'(\d+)\+?\s*years?\s*(?:of\s*)?experience',
        r'minimum\s*(\d+)\s*years?',
        r'at\s*least\s*(\d+)\s*years?',
        r'fresh\s*graduate',
        r'no\s*experience\s*required'
    ]
    desc_lower = description.lower()
    if re.search(r'fresh\s*graduate|no\s*experience', desc_lower):
        return "0-1 years"
    for pattern in patterns:
        match = re.search(pattern, desc_lower)
        if match:
            groups = match.groups()
            if len(groups) == 2:
                return f"{groups[0]}-{groups[1]} years"
            elif len(groups) == 1:
                return f"{groups[0]}+ years"
    return "Not specified"


def preprocess():
    print("Loading JobStreet Malaysia dataset...")
    df = pd.read_csv(INPUT_PATH, encoding='latin-1')
    print(f"Total rows loaded: {len(df)}")

    print("\nStep 1: Filtering ICT jobs...")
    ict_df = df[
        df['category'].str.contains(
            'Information & Communication Technology',
            case=False, na=False
        )
    ].copy()
    print(f"ICT jobs found: {len(ict_df)}")

    print("\nStep 2: Mapping job titles to ICT role categories...")
    ict_df['role_category'] = ict_df['job_title'].apply(map_role_category)
    mapped_df = ict_df[ict_df['role_category'].notna()].copy()
    print(f"Jobs with matched role category: {len(mapped_df)}")
    print("\nRole distribution:")
    print(mapped_df['role_category'].value_counts())

    print("\nStep 3: Cleaning text fields...")
    mapped_df['job_title'] = mapped_df['job_title'].apply(clean_text)
    mapped_df['company'] = mapped_df['company'].apply(clean_text)
    mapped_df['descriptions'] = mapped_df['descriptions'].apply(clean_text)
    mapped_df['location'] = mapped_df['location'].apply(clean_text)

    print("\nStep 4: Parsing salary...")
    mapped_df[['salary_min', 'salary_max']] = mapped_df['salary'].apply(
        lambda x: pd.Series(parse_salary(x))
    )

    print("\nStep 5: Extracting skills from descriptions...")
    mapped_df['extracted_skills'] = mapped_df['descriptions'].apply(extract_skills)

    print("\nStep 6: Parsing experience requirements...")
    mapped_df['experience_required'] = mapped_df['descriptions'].apply(parse_experience)

    print("\nStep 7: Removing duplicates and low-quality rows...")
    mapped_df = mapped_df.drop_duplicates(subset=['job_title', 'company'])
    mapped_df = mapped_df[mapped_df['extracted_skills'].apply(len) > 0]
    print(f"Jobs after cleaning: {len(mapped_df)}")

    print("\nStep 8: Building final dataset...")
    jobs = []
    skipped = 0
    for _, row in mapped_df.iterrows():
        all_skills = row['extracted_skills']
        soft_skills_lower = {
            "communication", "teamwork", "problem solving",
            "networking basics", "microsoft office"
        }
        skills = [s for s in all_skills if s.lower() not in soft_skills_lower]
        if len(skills) < 2:
            skipped += 1
            continue

        exp_required = row['experience_required']
        exp_level = get_experience_level(exp_required)
        seniority = get_seniority_from_title(row['job_title'])

        job = {
            "job_id": str(row['job_id']),
            "title": row['job_title'],
            "company": row['company'],
            "location": row['location'],
            "employment_type": row.get('type', 'Full time'),
            "experience_required": exp_required,
            "experience_level": exp_level,
            "seniority": seniority,
            "salary_min": int(row['salary_min']) if pd.notna(row['salary_min']) else None,
            "salary_max": int(row['salary_max']) if pd.notna(row['salary_max']) else None,
            "required_skills": skills,
            "preferred_skills": [],
            # Full description kept here (not truncated) since this dataset
            # file is generated once, not per request — any display-length
            # truncation should happen at the API/display layer instead
            # (job_recommender_agent.py / Jobs.jsx's "Show more" toggle),
            # where it can be changed without re-running this pipeline.
            "description": row['descriptions'],
            "role_category": row['role_category'],
            "listing_date": row.get('listingDate', ''),
            "source": "JobStreet Malaysia"
        }
        jobs.append(job)

    print(f"Jobs skipped (less than 2 skills): {skipped}")

    output = {
        "metadata": {
            "source": "JobStreet Malaysia",
            "original_dataset": "azrai99/job-dataset (Hugging Face)",
            "market": "Malaysia",
            "currency": "MYR",
            "total_jobs": len(jobs),
            "preprocessing_steps": [
                "Filtered ICT category from 59306 total jobs",
                "Mapped job titles to 8 ICT role categories",
                "Cleaned encoding issues in salary and text fields",
                "Extracted skills from job descriptions using keyword matching",
                "Parsed experience requirements using regex",
                "Removed duplicates and zero-skill entries"
            ],
            "roles_covered": list(mapped_df['role_category'].unique())
        },
        "jobs": jobs
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"\nSaved to {OUTPUT_PATH}")
    print(f"Total ICT jobs processed: {len(jobs)}")

    print("\nSample output — first job:")
    print(json.dumps(jobs[0], indent=2))

    print("\nSalary coverage:")
    salary_available = sum(1 for j in jobs if j['salary_min'] is not None)
    print(f"  Jobs with salary: {salary_available} / {len(jobs)}")

    print("\nTop skills found:")
    from collections import Counter
    all_skills = [s for j in jobs for s in j['required_skills']]
    top_skills = Counter(all_skills).most_common(10)
    for skill, count in top_skills:
        print(f"  {skill}: {count} jobs")


if __name__ == "__main__":
    preprocess()