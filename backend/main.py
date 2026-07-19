# backend/main.py — added resume router

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routes import auth, analyze, jobs, progress
from routes import admin   # admin dashboard
from routes import resume  # resume parsing endpoint
from routes import export  # roadmap PDF export
from routes import compare # compare 2 roles
from routes import notify  # milestone email notifications
from routes import courses  # live Coursera link lookup


app = FastAPI(
    title="CareerPath AI API",
    description="Multi-Agent ICT Career Pathing System",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router,    prefix="/api/auth",    tags=["Auth"])
app.include_router(analyze.router, prefix="/api/analyze", tags=["Analysis"])
app.include_router(jobs.router,    prefix="/api/jobs",    tags=["Jobs"])
app.include_router(progress.router,prefix="/api/progress",tags=["Progress"])
app.include_router(admin.router,   prefix="/api/admin",   tags=["Admin"])
app.include_router(resume.router,  prefix="/api/resume",  tags=["Resume"])
app.include_router(export.router,  prefix="/api/export",  tags=["Export"])
app.include_router(compare.router, prefix="/api/compare", tags=["Compare"])
app.include_router(notify.router,  prefix="/api/notify",  tags=["Notify"])  
app.include_router(courses.router, prefix="/api/courses", tags=["Courses"])


@app.get("/")
def root():
    return {"status": "running", "app": "CareerPath AI", "docs": "/docs"}