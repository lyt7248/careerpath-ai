# CareerPath AI — Setup Instructions
# React + FastAPI version

## Folder Structure After Setup

```
careerpath_ai/
├── backend/
│   ├── main.py
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── analyze.py
│   │   ├── jobs.py
│   │   └── progress.py
│   ├── agents/       ← COPY from old project
│   ├── utils/        ← COPY from old project
│   ├── retrieval/    ← COPY from old project
│   ├── data/         ← COPY from old project
│   └── raw_data/     ← COPY from old project
│
└── frontend/
    ├── src/
    │   ├── pages/
    │   ├── components/
    │   ├── api/
    │   ├── App.jsx
    │   ├── main.jsx
    │   └── index.css
    ├── index.html
    ├── package.json
    └── vite.config.js
```

## Step 1 — Copy existing Python files into backend/

Copy these folders from your old project into backend/:
- agents/
- utils/
- retrieval/
- data/
- raw_data/
- orchestrator.py
- .env

## Step 2 — Install Python packages (backend)

```bash
cd careerpath_ai/backend
pip install fastapi uvicorn python-multipart
pip install openai chromadb sentence-transformers
pip install pandas scikit-learn python-dotenv
```

## Step 3 — Install Node packages (frontend)

```bash
cd careerpath_ai/frontend
npm install
```

## Step 4 — Run both servers

Terminal 1 (backend):
```bash
cd careerpath_ai/backend
uvicorn main:app --reload --port 8000
```

Terminal 2 (frontend):
```bash
cd careerpath_ai/frontend
npm run dev
```

## Step 5 — Open browser

Go to: http://localhost:5173

## API Docs

Go to: http://localhost:8000/docs
