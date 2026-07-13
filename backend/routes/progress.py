import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import APIRouter
from pydantic import BaseModel
from utils.database import (
    save_skill_progress, load_skill_progress,
    get_progress_history, save_checklist_snapshot, get_checklist_history
)
# FIX (KD-01): this endpoint previously had no lock at all, and a first
# attempted fix wrapped the write in its OWN separate lock defined locally
# in this file — which gave no real protection, since analyze.py's
# sync-skill-completion (which also reads/writes skill_progress_json, via
# database.py's _sync_progress_with_known_skills) used a DIFFERENT lock
# object entirely. Both modules now import the SAME shared per-user lock,
# so a Tracker toggle's saveProgress() call and its accompanying
# syncSkillCompletion() call (both fired from the same click, see
# Tracker.jsx's updateSkill()) correctly serialize against each other, not
# just against other calls within their own module.
from utils.locks import get_user_lock

router = APIRouter()


class ProgressRequest(BaseModel):
    user_id:         str
    progress:        dict
    completed_count: int = 0
    total_count:     int = 0


@router.post("/save")
def save_progress(req: ProgressRequest):
    with get_user_lock(req.user_id):
        current = load_skill_progress(req.user_id) or {}
        for phase_idx, skills in req.progress.items():
            current.setdefault(phase_idx, {}).update(skills)
        save_skill_progress(req.user_id, current)

        if req.total_count > 0:
            # Recompute from the TRUE merged state, not the client's
            # possibly-stale count (Tracker.jsx's completedNow is computed
            # from the same potentially-stale `updated` object), so the
            # checklist snapshot trend stays consistent with what's
            # actually stored in skill_progress_json.
            true_completed_count = sum(
                1 for phase in current.values()
                for v in phase.values() if v == "completed"
            )
            save_checklist_snapshot(req.user_id, true_completed_count, req.total_count)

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