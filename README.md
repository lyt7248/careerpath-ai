# CareerPath AI

A multi-agent ICT career pathing and skill-gap analysis web system. CareerPath AI takes a user's current background and target ICT role, identifies the skill gap against real market data, and generates a personalised, evidence-grounded learning roadmap with course recommendations and matched job postings.

Built as a Final Year Project at Asia Pacific University (APU3F2511CS/AI).

---

## Overview

CareerPath AI runs a pipeline of six specialised agents to turn a short profile description into a complete career plan:

| # | Agent | Responsibility |
|---|-------|-----------------|
| 1 | **Profile Agent** | Parses free text or an uploaded resume into a structured profile (current role, skills, target role, experience, education, background relevance) |
| 2 | **Skill Gap Agent** | Compares the user's current skills against the target role's required/advanced skills using semantic similarity |
| 3 | **Market Intelligence Agent** | Retrieves salary, demand trend, certifications, and related roles for the target role, grounded in a RAG pipeline |
| 4 | **Roadmap Agent** | Generates a phased learning roadmap (required skills → advanced skills → soft skills/job readiness), paced using real course-duration data |
| 5 | **Explainability Agent** | Produces a plain-language explanation of why each phase was recommended, citing real market data and matched courses |
| 6 | **Job Recommender Agent** | Matches the user's profile against real ICT job postings and ranks them by skill overlap |

All agents are orchestrated by `orchestrator.py`, which runs the pipeline in sequence and assembles the final result.

## Tech Stack

**Frontend**
- React 18 + Vite
- Tailwind CSS v4
- lucide-react (icons)
- recharts (progress trend chart on the Roadmap Tracker page)

**Backend**
- Python 3.11 + FastAPI (9 routers)
- SQLite (7-table schema: users, roadmaps, saved jobs, progress history, checklist history, roadmap history, password reset tokens)
- ChromaDB (vector store for market-intelligence RAG)
- OpenAI GPT-4o-mini (profile parsing, roadmap generation, explanations)
- sentence-transformers `all-MiniLM-L6-v2` (skill matching, course matching, focus-area detection)
- ReportLab (roadmap PDF export)
- smtplib (milestone and password-reset emails)

**Data pipeline**
- `pandas` for CSV/dataset processing
- `langdetect` for course-language filtering

## Data Sources

| Dataset | Source | Used for |
|---|---|---|
| O\*NET occupational data | O\*NET (Jul 2024 – Jun 2025) | Required/advanced skills per role, skill frequency |
| JobStreet Malaysia | `azrai99/job-dataset` (HuggingFace, CC BY 4.0) | Real salary figures, demand trend, job postings for the Job Recommender |
| Coursera Course Dataset | Kaggle / GitHub (2023 update) | Real course names, durations, and taught skills for roadmap resources |

No trained models are used — GPT-4o-mini and all-MiniLM-L6-v2 are used as fixed, pre-trained components. Methodology combines RUP (software lifecycle) with CRISP-DM (data pipeline).

## Project Structure

```
backend/
├── main.py                  # FastAPI app entrypoint, router registration
├── orchestrator.py          # Runs the 6-agent pipeline end to end
├── merge_onet_data.py       # Merges raw per-role O*NET CSVs into the two master datasets
├── agents/                  # profile_agent, skill_gap_agent, market_agent,
│                             # roadmap_agent, explainability_agent, job_recommender_agent
├── routes/                  # auth, analyze, jobs, progress, admin, resume,
│                             # export, compare, notify, courses
├── utils/                   # database, email_service, resume_extractor,
│                             # course_links, ict_acronyms, locks, session_manager
├── retrieval/                # vector_store.py — builds/queries the ChromaDB RAG store
├── scripts/                 # process_onet_data, process_jobstreet, process_courses,
│                             # compute_salaries, enrich_frequencies
├── evaluation/               # compute_match_precision, export_audit_csv,
│                             # llm_judge_course_relevance — course-matching precision audit
├── raw_data/                 # Source CSVs: coursera_data, jobstreet_malaysia,
│                             # per-role O*NET Hot/In-Demand Technologies exports
├── data/                    # role_skills.json, ict_jobs.json, courses_master.json,
│                             # onet_hot/indemand_technologies_master.csv, careerpath.db (SQLite)
├── chroma_db/                # Persisted ChromaDB vector store (generated, gitignored)
└── tests/                   # pytest regression tests

frontend/
├── src/
│   ├── pages/                # Onboarding, Dashboard, SkillGap, Roadmap, Jobs,
│   │                          # Explainability, Tracker, Profile, CompareRoles,
│   │                          # RoadmapHistory, UpdateGoals, AdminDashboard, Login, ResetPassword
│   ├── components/           # Sidebar, Logo, ResumeUpload
│   └── api/client.js         # Axios client for all backend calls
```

## Setup

### Prerequisites
- Python 3.11+
- Node.js 18+
- An OpenAI API key
- (Optional, for email features) an SMTP account, e.g. a Gmail App Password

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Create a `.env` file in `backend/` with:

```
OPENAI_API_KEY=your-openai-api-key
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_FROM_NAME=CareerPath AI
```

> **Never commit your `.env` file or any real API keys/credentials to version control.**

Generate the datasets (only needed once, or when raw data changes — order matters, since later steps read files earlier steps produce):

```bash
python merge_onet_data.py            # raw per-role O*NET CSVs → data/onet_*_technologies_master.csv
python scripts/process_onet_data.py  # master O*NET CSVs + raw JobStreet data → data/role_skills.json
python scripts/enrich_frequencies.py # attaches real O*NET frequency provenance to role_skills.json
python scripts/process_jobstreet.py  # raw JobStreet CSV → data/ict_jobs.json
python scripts/process_courses.py    # raw Coursera CSV + role_skills.json → data/courses_master.json
python scripts/compute_salaries.py   # raw JobStreet CSV → updates role_skills.json salary/demand data
```

Build the RAG vector store used by the Market Intelligence Agent (regenerate whenever `role_skills.json` changes — this can also be triggered later from the Admin dashboard's "Refresh Embeddings" button):

```bash
python retrieval/vector_store.py
```

Start the API:

```bash
uvicorn main:app --reload --port 8000
```

The API is now available at `http://localhost:8000` (interactive docs at `/docs`).

### Frontend

```bash
cd frontend
npm install
npm run dev
```

The app runs at `http://localhost:5173` by default and expects the backend at `http://localhost:8000/api`.

## Running Tests

```bash
cd backend
python -m pytest tests/ -v
```

## Key Features

- **Resume or manual onboarding** — parse a PDF/DOCX resume or fill in a guided multi-step form
- **Skill gap analysis** — semantic matching (not just keyword matching) against O\*NET-grounded role requirements
- **Evidence-grounded roadmap** — every recommended skill traces back to a real required/advanced skill; every course reference is a real Coursera listing with a real duration
- **Explainability** — plain-language reasoning for every phase, backed by retrieved market data and matched courses
- **Job matching** — real JobStreet Malaysia postings ranked by skill overlap, with the option to set a specific posting as your target
- **Progress tracker** — per-skill completion checklist with a live trend chart (recharts) plotting completion % over time; the trend reflects genuine increases *and* decreases (un-completing a skill shows as a real dip, not just forward progress)
- **Password visibility toggles** — show/hide icons on every password field (Login, Create Account, Reset Password, Profile's Change Password)
- **Roadmap history** — view and restore any past roadmap version, including its checklist state
- **Compare roles** — side-by-side skill-gap comparison between two ICT roles
- **PDF export** — download your roadmap as a styled PDF
- **Admin dashboard** — user management, usage stats, and embedding refresh

## License

Academic project — not licensed for commercial use.
