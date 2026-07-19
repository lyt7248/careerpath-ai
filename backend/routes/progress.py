import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from utils.database import (
    save_skill_progress, load_skill_progress,
    get_progress_history, save_checklist_snapshot, get_checklist_history
)
# Shared per-user lock (also used by analyze.py) so a Tracker toggle's
# saveProgress() call and its accompanying syncSkillCompletion() call
# correctly serialize against each other.
from utils.locks import get_user_lock

router = APIRouter()


class ProgressRequest(BaseModel):
    user_id:         str
    progress:        dict
    completed_count: int = 0
    total_count:     int = 0


@router.post("/save")
def save_progress(req: ProgressRequest):
    """
    Saves progress under a per-user lock, with a controlled failure
    path if the save itself fails (e.g. a locked/corrupted SQLite file
    or disk-full condition) rather than surfacing a raw 500.
    """
    try:
        with get_user_lock(req.user_id):
            current = load_skill_progress(req.user_id) or {}
            for phase_idx, skills in req.progress.items():
                current.setdefault(phase_idx, {}).update(skills)
            save_skill_progress(req.user_id, current)

            if req.total_count > 0:
                # Recomputed from the merged state rather than the client's
                # possibly-stale count, so the checklist snapshot trend stays
                # consistent with what's actually stored.
                true_completed_count = sum(
                    1 for phase in current.values()
                    for v in phase.values() if v == "completed"
                )
                save_checklist_snapshot(req.user_id, true_completed_count, req.total_count)
    except Exception as e:
        # Fails closed with a clean, controlled message rather than an
        # unhandled crash. The lock releases itself via its own __exit__
        # regardless of how the `with` block exits.
        raise HTTPException(
            status_code=500,
            detail=f"Failed to save progress: {type(e).__name__}: {str(e)}"
        )

    return {"status": "saved"}


@router.get("/load/{user_id}")
def get_progress(user_id: str):
    data = load_skill_progress(user_id)
    return data or {}


@router.get("/history/{user_id}")
def get_history(user_id: str):
    """Skill gap trend (AI re-analysis events) — not currently shown on
    Tracker, kept available in case it's surfaced elsewhere later."""
    return {"history": get_progress_history(user_id)}


@router.get("/checklist-history/{user_id}")
def get_checklist_progress_history(user_id: str):
    """Roadmap checklist completion trend — what Tracker.jsx displays."""
    return {"history": get_checklist_history(user_id)}