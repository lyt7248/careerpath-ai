import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from utils.database import get_connection, init_db, load_user_roadmap, save_user_roadmap
from utils.email_service import send_milestone_email, is_email_configured

router = APIRouter()


class MilestoneNotifyRequest(BaseModel):
    user_id:      str
    phase_name:   str
    phase_number: int
    total_phases: int
    target_role:  str


@router.post("/milestone-complete")
def notify_milestone_complete(req: MilestoneNotifyRequest):
    """
    Sends a milestone email when a phase is freshly completed.

    Guards against re-sending using a persistent record
    (profile["milestone_phases_notified"]) rather than trusting the
    frontend's single-click before/after check alone — that check can be
    fooled by a sequence like: complete all skills in a phase (milestone
    sent) -> un-complete one skill -> re-complete it. This endpoint is the
    single source of truth for whether a given phase has already
    triggered an email.
    """
    existing = load_user_roadmap(req.user_id)
    if not existing:
        raise HTTPException(status_code=404, detail="No existing roadmap found for this user.")

    profile = existing.get("profile", {}) or {}
    notified_phases = list(profile.get("milestone_phases_notified", []) or [])

    if req.phase_number in notified_phases:
        return {"sent": False, "reason": "already_notified", "email_configured": is_email_configured()}

    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute("SELECT name, email FROM users WHERE user_id = ?", (req.user_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="User not found.")
    name, email = row

    sent = send_milestone_email(
        to_email=email, to_name=name,
        phase_name=req.phase_name, phase_number=req.phase_number,
        total_phases=req.total_phases, target_role=req.target_role
    )

    # Recorded as notified regardless of whether the SMTP send actually
    # succeeded, since the milestone itself (completing the phase) only
    # happens once and a transient SMTP hiccup shouldn't cause a retry
    # backlog later. is_email_configured() lets the frontend show an
    # honest "not set up" message if email isn't configured at all.
    notified_phases.append(req.phase_number)
    profile["milestone_phases_notified"] = notified_phases
    save_user_roadmap(
        user_id          = req.user_id,
        profile          = profile,
        skill_gap        = existing.get("skill_gap", {}),
        market_data      = existing.get("market_data", {}),
        roadmap          = existing.get("roadmap", {}),
        explanation      = existing.get("explanation", {}),
        recommended_jobs = existing.get("recommended_jobs", [])
    )

    return {"sent": sent, "email_configured": is_email_configured()}


@router.get("/email-status")
def email_status():
    """Lets the frontend check (without exposing credentials) whether email
    is actually configured, so it can show an honest UI message either way."""
    return {"configured": is_email_configured()}