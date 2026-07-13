import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from agents.job_recommender_agent import run_job_recommender_agent, search_jobs
from utils.database import save_job, list_saved_jobs, delete_saved_job

router = APIRouter()


class JobRequest(BaseModel):
    profile: dict
    top_n:   int = 10


@router.post("/recommend")
def recommend_jobs(req: JobRequest):
    
    try:
        jobs = run_job_recommender_agent(req.profile, req.top_n)
        return {"jobs": jobs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class JobSearchRequest(BaseModel):
    profile: dict
    query:   str
    limit:   int = 30


@router.post("/search")
def search_jobs_route(req: JobSearchRequest):
    try:
        jobs = search_jobs(req.profile, req.query, req.limit)
        return {"jobs": jobs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------- Bookmarked jobs (Phase 3) ----------

class SaveJobRequest(BaseModel):
    user_id: str
    job:     dict


@router.post("/save")
def save_job_endpoint(req: SaveJobRequest):
    try:
        save_job(req.user_id, req.job)
        return {"status": "saved"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/saved/{user_id}")
def get_saved_jobs(user_id: str):
    try:
        return {"jobs": list_saved_jobs(user_id)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/saved/{user_id}/{job_id}")
def remove_saved_job(user_id: str, job_id: str):
    try:
        delete_saved_job(user_id, job_id)
        return {"status": "deleted"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))