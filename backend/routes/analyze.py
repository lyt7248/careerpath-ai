import sys
import os
import re
import traceback
import threading

# Add backend root to path
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT    = os.path.dirname(BACKEND)
sys.path.insert(0, BACKEND)
sys.path.insert(0, ROOT)

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List, Optional

from orchestrator import run_orchestrator
from utils.database import (
    save_user_roadmap, load_user_roadmap,
    # Roadmap history (view + restore)
    get_roadmap_history, get_roadmap_history_entry, restore_roadmap_from_history,
    # Reinstates a restored history entry's saved checklist state after
    # save_user_roadmap()'s reset_progress zeroes it out.
    save_skill_progress,
)
from agents.skill_gap_agent import run_skill_gap_agent, compute_skill_gap_core
from agents.roadmap_agent import run_roadmap_agent
from agents.explainability_agent import run_explainability_agent
import json

# Shared per-user lock registry (also used by progress.py) so every code
# path touching a given user's roadmap or progress data serializes against
# the same lock object.
from utils.locks import get_user_lock as _get_user_lock

from openai import OpenAI
_classify_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

router = APIRouter()


# Fixed pattern list (mirrored from the frontend) catches well-known ICT
# certifications instantly, with no API call. Only when a term matches
# nothing known does this fall through to a real classification call —
# not matching a pattern only means it isn't a known certification name,
# not that it's a plain skill, so an unlisted certification still gets a
# real judgement.
_CERT_PATTERNS = [
    r"\bcompTIA\b", r"\baws certified\b", r"\bmicrosoft certified\b",
    r"\bgoogle (cloud )?certified\b", r"\bazure fundamentals\b",
    r"\bpmp\b", r"\bcissp\b", r"\bcism\b", r"\bcisa\b", r"\bceh\b",
    r"\bccna\b", r"\bccnp\b", r"\bccie\b", r"\bitil\b",
    r"\bscrum master\b", r"\b(c|p)sm\b", r"\bsix sigma\b",
    r"\bsecurity\+", r"\bnetwork\+", r"\bcloud\+", r"\bserver\+",
    r"\blinux\+", r"\ba\+", r"\bprince2\b", r"\btogaf\b",
    r"\bcertifi(ed|cate|cation)\b", r"\blicense(d)?\b",
]
_CERT_PATTERNS_COMPILED = [re.compile(p, re.IGNORECASE) for p in _CERT_PATTERNS]


def _matches_known_cert_pattern(text: str) -> bool:
    return any(p.search(text) for p in _CERT_PATTERNS_COMPILED)


def _classify_ambiguous_entry(text: str) -> str:
    
    prompt = f"""
Classify the following term as "skill", "certification", or "invalid".

A CERTIFICATION is a formal, named credential issued by a specific
organisation that someone can pass, earn, or hold — it has a recognisable
proper name and an issuing body (e.g. "CompTIA Security+", "AWS Certified
Solutions Architect", "PMP", "CISSP").

A SKILL is a real, nameable technology, tool, programming language,
domain knowledge area, or general competency a person can have or know,
including soft skills (e.g. "Python", "Docker", "Critical Thinking",
"Leadership").

INVALID is anything that is not a real, recognisable skill or
certification at all: random characters, keyboard mashing, a single
repeated letter, or a term with no meaningful connection to any job
related ability (e.g. "abc", "asdf", "xyz123", "qwerty", "test").

Term: "{text}"

Return only one word, exactly: skill OR certification OR invalid. No explanation.
"""
    try:
        response = _classify_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=5,
        )
        raw = response.choices[0].message.content.strip().lower()
        if "invalid" in raw:
            return "invalid"
        return "certification" if "certif" in raw else "skill"
    except Exception as e:
        
        print(f"[API] classify-entry LLM fallback failed, defaulting to 'skill': {e}")
        return "skill"


class ClassifyEntryRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=60)
    intended_category: str  # "skill" or "certification" — whichever box the user typed it into


@router.post("/classify-entry")
def classify_entry(req: ClassifyEntryRequest):
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text cannot be empty.")
    if req.intended_category not in ("skill", "certification"):
        raise HTTPException(status_code=400, detail="intended_category must be 'skill' or 'certification'.")

    if _matches_known_cert_pattern(text):
        detected = "certification"
    else:
        detected = _classify_ambiguous_entry(text)

    is_valid = detected != "invalid"
    return {
        "detected_category": detected,
        "mismatch": is_valid and detected != req.intended_category,
        "valid": is_valid,
    }




class AnalyzeRequest(BaseModel):
    user_id:          str
    current_role:     str
    current_skills:   List[str]
    target_role:      str
    # 0-50 is a generous real-world ceiling (roughly a full career span)
    # that rejects obviously invalid entries (e.g. a typo like 10000) before
    # they get embedded into the Roadmap/Profile Agent prompts. The frontend
    # should mirror this, but this is the actual enforced guarantee since a
    # direct API call bypasses any client-side limit.
    experience_years: int = Field(..., ge=0, le=50)
    education:        str
    # 500 chars matches the cap enforced client-side on the Update Goals
    # textarea; this is the actual guarantee, since goals text is embedded
    # verbatim into two separate LLM prompts.
    goals:             str = Field(default="", max_length=500)
    certifications:   List[str] = []


@router.post("/run")
def run_analysis(req: AnalyzeRequest):
    print(f"\n[API] /analyze/run called")
    print(f"  user_id:          {req.user_id}")
    print(f"  target_role:      {req.target_role}")
    print(f"  current_role:     {req.current_role}")
    print(f"  experience_years: {req.experience_years}")
    print(f"  current_skills:   {req.current_skills}")

    lock = _get_user_lock(req.user_id)
    lock.acquire()
    try:
        user_input = (
            f"I am a {req.current_role} with skills in "
            f"{', '.join(req.current_skills) or 'no skills yet'}. "
            f"I have {req.experience_years} years of experience. "
            f"I want to become a {req.target_role}. "
            f"Education: {req.education}. "
            f"Goals: {req.goals}"
        )

        print(f"[API] Running orchestrator...")
        result = run_orchestrator(user_input, goals=req.goals)
        print(f"[API] Orchestrator completed successfully")

        if req.certifications:
            result["profile"]["certifications"] = req.certifications

        save_user_roadmap(
            user_id          = req.user_id,
            profile          = result.get("profile", {}),
            skill_gap        = result.get("skill_gap", {}),
            market_data      = result.get("market_data", {}),
            roadmap          = result.get("roadmap", {}),
            explanation      = result.get("explanation", {}),
            recommended_jobs = result.get("recommended_jobs", []),
            reset_progress   = True
        )
        print(f"[API] Roadmap saved to database for user {req.user_id}")

        return result

    except FileNotFoundError as e:
        print(f"\n[ERROR] File not found: {e}")
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=(
                f"Missing data file: {e}. "
                f"Run process_onet_data.py and process_jobstreet.py first."
            )
        )
    except Exception as e:
        print(f"\n[ERROR] {type(e).__name__}: {e}")
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"{type(e).__name__}: {str(e)}"
        )
    finally:
        lock.release()

class UpdateProfileFieldsRequest(BaseModel):
    user_id:           str
    # Optional (defaults to None, falling back to the existing stored
    # value) so callers that don't send it keep working unchanged.
    # current_role feeds background_relevance (roadmap pacing and
    # job-matching seniority), so it needs to be editable here too.
    current_role:      Optional[str] = None
    current_skills:    List[str]
    # Same bound as AnalyzeRequest.experience_years above, since this is a
    # second independent entry point that could accept the same invalid
    # values after initial onboarding.
    experience_years:  int = Field(..., ge=0, le=50)
    education:         str
    certifications:    List[str] = []


@router.post("/update-profile")
def update_profile_fields(req: UpdateProfileFieldsRequest):
    print(f"\n[API] /analyze/update-profile called for user {req.user_id}")
    lock = _get_user_lock(req.user_id)
    lock.acquire()
    try:
        existing = load_user_roadmap(req.user_id)
        if not existing:
            raise HTTPException(status_code=404, detail="No existing roadmap found for this user.")

        existing_profile = existing.get("profile", {}) or {}
        # Uses req.current_role when the frontend sends a non-empty value;
        # falls back to the existing stored value otherwise, so callers
        # that don't send this field keep working unchanged.
        current_role = (req.current_role or "").strip() or existing_profile.get("current_role", "Student")
        target_role  = existing_profile.get("target_role", "")
        goals        = existing_profile.get("goals", "")

        user_input = (
            f"I am a {current_role} with skills in "
            f"{', '.join(req.current_skills) or 'no skills yet'}. "
            f"I have {req.experience_years} years of experience. "
            f"I want to become a {target_role}. "
            f"Education: {req.education}. "
            f"Goals: {goals}"
        )

        result = run_orchestrator(user_input, goals=goals)

        result["profile"]["current_skills"] = req.current_skills
        result["profile"]["certifications"] = req.certifications

        job_required = existing_profile.get("target_job_required_skills")
        if job_required:
            result["profile"]["target_job_required_skills"]  = job_required
            result["profile"]["target_job_preferred_skills"] = existing_profile.get("target_job_preferred_skills")
            result["profile"]["target_job_salary_min"]       = existing_profile.get("target_job_salary_min")
            result["profile"]["target_job_salary_max"]       = existing_profile.get("target_job_salary_max")
            result["profile"]["target_job_title"]            = existing_profile.get("target_job_title")
            result["profile"]["target_company"]              = existing_profile.get("target_company")

            roles_data = _load_roles_data()
            job_skill_gap = _compute_active_skill_gap(result["profile"], roles_data)
            result["skill_gap"]   = job_skill_gap
            result["roadmap"]     = run_roadmap_agent(result["profile"], job_skill_gap, result["market_data"])
            result["explanation"] = run_explainability_agent(
                result["profile"], job_skill_gap, result["market_data"], result["roadmap"]
            )
            print(f"[API] Job-specific target preserved through profile edit: "
                  f"gap now {job_skill_gap.get('gap_percentage')}%")

        old_skills = set(existing_profile.get("current_skills", []) or [])
        new_skills = set(req.current_skills or [])
        skills_removed = bool(old_skills - new_skills)

        save_user_roadmap(
            user_id          = req.user_id,
            profile          = result.get("profile", {}),
            skill_gap        = result.get("skill_gap", {}),
            market_data      = result.get("market_data", {}),
            roadmap          = result.get("roadmap", {}),
            explanation      = result.get("explanation", {}),
            recommended_jobs = existing.get("recommended_jobs", []),
            reset_progress   = skills_removed
        )
        print(f"[API] Profile fields updated and roadmap recalculated for {req.user_id}")
        return result

    except HTTPException:
        raise
    except Exception as e:
        print(f"\n[ERROR] update_profile_fields: {type(e).__name__}: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")
    finally:
        lock.release()


class UpdateTargetRequest(BaseModel):
    user_id:    str
    target_role: str
    job_title:  str = ""
    company:    str = ""
    job_required_skills:  List[str] = []
    job_preferred_skills: List[str] = []
    job_salary_min: Optional[float] = None
    job_salary_max: Optional[float] = None


@router.post("/update-target")
def update_target(req: UpdateTargetRequest):
    print(f"\n[API] /analyze/update-target — user {req.user_id}, "
          f"target_role='{req.target_role}', job_title='{req.job_title}', "
          f"job_required_skills={len(req.job_required_skills)}")
    lock = _get_user_lock(req.user_id)
    lock.acquire()
    try:
        roles_data = _load_roles_data()
        valid_titles = {r["title"].lower() for r in roles_data.get("roles", [])}
        if req.target_role.lower() not in valid_titles:
            raise HTTPException(
                status_code=400,
                detail=f"'{req.target_role}' is not a recognised role category. "
                       f"Known categories: {sorted({r['title'] for r in roles_data.get('roles', [])})}"
            )

        existing = load_user_roadmap(req.user_id)
        if not existing:
            raise HTTPException(status_code=404, detail="No existing roadmap found for this user.")

        old_profile = existing.get("profile", {}) or {}

        user_input = (
            f"I am a {old_profile.get('current_role', 'Student')} with skills in "
            f"{', '.join(old_profile.get('current_skills', [])) or 'no skills yet'}. "
            f"I have {old_profile.get('experience_years', 0)} years of experience. "
            f"I want to become a {req.target_role}. "
            f"Education: {old_profile.get('education', '')}. "
            f"Goals: {old_profile.get('goals', '')}"
        )

        result = run_orchestrator(user_input, goals=old_profile.get("goals", ""))

        if req.job_required_skills:
            result["profile"]["target_job_required_skills"]  = req.job_required_skills
            result["profile"]["target_job_preferred_skills"]  = req.job_preferred_skills
            result["profile"]["target_job_salary_min"]        = req.job_salary_min
            result["profile"]["target_job_salary_max"]        = req.job_salary_max
        else:
            result["profile"].pop("target_job_required_skills", None)
            result["profile"].pop("target_job_preferred_skills", None)
            result["profile"].pop("target_job_salary_min", None)
            result["profile"].pop("target_job_salary_max", None)

        if req.job_required_skills:
            canonical_gap_pct = result.get("skill_gap", {}).get("gap_percentage")
            job_skill_gap = _compute_active_skill_gap(result["profile"], roles_data)
            job_skill_gap["job_title"] = req.job_title

            result["skill_gap"] = job_skill_gap
            result["roadmap"]   = run_roadmap_agent(result["profile"], job_skill_gap, result["market_data"])
            result["explanation"] = run_explainability_agent(
                result["profile"], job_skill_gap, result["market_data"], result["roadmap"]
            )
            print(f"[API] Using JOB-SPECIFIC gap for '{req.job_title}': "
                  f"{job_skill_gap['gap_percentage']}% (vs role-generic gap would've been "
                  f"{canonical_gap_pct}% before override)")

        result["profile"]["target_job_title"] = req.job_title or req.target_role
        result["profile"]["target_company"]   = req.company
        result["profile"]["tracker_added_skills"] = []
        result["profile"]["milestone_phases_notified"] = []

        save_user_roadmap(
            user_id          = req.user_id,
            profile          = result.get("profile", {}),
            skill_gap        = result.get("skill_gap", {}),
            market_data      = result.get("market_data", {}),
            roadmap          = result.get("roadmap", {}),
            explanation      = result.get("explanation", {}),
            recommended_jobs = existing.get("recommended_jobs", []),
            reset_progress   = True
        )

        print(f"[API] Target fully regenerated for {req.user_id}: "
              f"{req.target_role} (gap: {result.get('skill_gap',{}).get('gap_percentage')}%)")
        return result

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")
    finally:
        lock.release()


class SyncSkillCompletionRequest(BaseModel):
    user_id:    str
    skill_name: str
    completed:  bool = True


def _load_roles_data():
    path = os.path.join(BACKEND, "data", "role_skills.json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _compute_active_skill_gap(profile: dict, roles_data: dict, embedding_cache: dict = None) -> dict:
    job_required = profile.get("target_job_required_skills") or []
    target_role  = profile.get("target_role", "")
    role_info = next(
        (r for r in roles_data.get("roles", []) if r["title"].lower() == target_role.lower()),
        None
    )

    if not job_required:
        return run_skill_gap_agent(profile, roles_data, embedding_cache)

    current_skills = profile.get("current_skills", [])
    job_preferred  = profile.get("target_job_preferred_skills") or []
    core = compute_skill_gap_core(current_skills, job_required, job_preferred, {}, embedding_cache)

    sal_min = profile.get("target_job_salary_min")
    sal_max = profile.get("target_job_salary_max")
    if sal_min is not None and sal_max is not None:
        salary, salary_source = round((sal_min + sal_max) / 2), "job-specific"
    else:
        salary, salary_source = (role_info["avg_salary_myr"] if role_info else None), "role-category-average"

    return {
        "target_role":    target_role,
        **core,
        "avg_salary_myr": salary,
        "salary_source":  salary_source,
        "demand_trend":   role_info["demand_trend"] if role_info else None,
        "certifications": role_info["certifications"] if role_info else [],
        "core_tasks":     role_info.get("core_tasks", []) if role_info else [],
        "job_specific":   True,
        "job_title":      profile.get("target_job_title", ""),
    }


@router.post("/sync-skill-completion")
def sync_skill_completion(req: SyncSkillCompletionRequest):
    print(f"\n[API] /analyze/sync-skill-completion — user {req.user_id}, "
          f"skill '{req.skill_name}', completed={req.completed}")
    lock = _get_user_lock(req.user_id)
    lock.acquire()
    try:
        existing = load_user_roadmap(req.user_id)
        if not existing:
            raise HTTPException(status_code=404, detail="No existing roadmap found for this user.")

        profile = existing.get("profile", {}) or {}
        current_skills  = list(profile.get("current_skills", []) or [])
        tracker_added   = list(profile.get("tracker_added_skills", []) or [])
        certifications       = list(profile.get("certifications", []) or [])
        tracker_added_certs  = list(profile.get("tracker_added_certifications", []) or [])

        skill_lower = (req.skill_name or "").lower()
        changed = False
        action = None

        if not skill_lower:
            return {"profile": profile, "skill_gap": existing.get("skill_gap", {}), "skill_changed": False}

        roles_data = _load_roles_data()
        role_info = next(
            (r for r in roles_data.get("roles", [])
             if r["title"].lower() == (profile.get("target_role") or "").lower()),
            None
        )
        known_certs_lc = {c.lower() for c in (role_info.get("certifications", []) if role_info else [])}
        is_certification = skill_lower in known_certs_lc

        if req.completed:
            if is_certification:
                already_known = any(c.lower() == skill_lower for c in certifications)
                if not already_known:
                    certifications.append(req.skill_name)
                    tracker_added_certs.append(req.skill_name)
                    changed = True
                    action = "added"
            else:
                already_known = any(s.lower() == skill_lower for s in current_skills)
                if not already_known:
                    current_skills.append(req.skill_name)
                    tracker_added.append(req.skill_name)
                    changed = True
                    action = "added"
        else:
            if is_certification:
                was_tracker_added = any(c.lower() == skill_lower for c in tracker_added_certs)
                if was_tracker_added:
                    certifications      = [c for c in certifications      if c.lower() != skill_lower]
                    tracker_added_certs = [c for c in tracker_added_certs if c.lower() != skill_lower]
                    changed = True
                    action = "removed"
            else:
                was_tracker_added = any(s.lower() == skill_lower for s in tracker_added)
                if was_tracker_added:
                    current_skills = [s for s in current_skills if s.lower() != skill_lower]
                    tracker_added  = [s for s in tracker_added  if s.lower() != skill_lower]
                    changed = True
                    action = "removed"

        if not changed:
            return {
                "profile":      profile,
                "skill_gap":    existing.get("skill_gap", {}),
                "skill_changed": False
            }

        profile["current_skills"] = current_skills
        profile["tracker_added_skills"] = tracker_added
        profile["certifications"] = certifications
        profile["tracker_added_certifications"] = tracker_added_certs

        new_skill_gap = _compute_active_skill_gap(profile, roles_data)

        existing_roadmap = existing.get("roadmap", {})
        new_explanation = run_explainability_agent(profile, new_skill_gap, existing.get("market_data", {}), existing_roadmap)

        save_user_roadmap(
            user_id          = req.user_id,
            profile          = profile,
            skill_gap        = new_skill_gap,
            market_data      = existing.get("market_data", {}),
            roadmap          = existing_roadmap,
            explanation      = new_explanation,
            recommended_jobs = existing.get("recommended_jobs", [])
        )

        print(f"[API] '{req.skill_name}' {action} — new gap: {new_skill_gap.get('gap_percentage')}%")
        return {
            "profile":       profile,
            "skill_gap":     new_skill_gap,
            "explanation":   new_explanation,
            "skill_changed": True,
            "action":        action
        }

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")
    finally:
        lock.release()


@router.get("/load/{user_id}")
def load_roadmap(user_id: str):
    print(f"\n[API] /analyze/load/{user_id} called")
    try:
        data = load_user_roadmap(user_id)
        if not data:
            raise HTTPException(
                status_code=404,
                detail="No roadmap found for this user"
            )
        print(f"[API] Roadmap loaded successfully for {user_id}")
        return data
    except HTTPException:
        raise
    except Exception as e:
        print(f"\n[ERROR] load_roadmap: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history/{user_id}")
def list_roadmap_history(user_id: str):
    try:
        entries = get_roadmap_history(user_id)
        return {"history": entries}
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/history/{user_id}/{history_id}")
def get_history_entry(user_id: str, history_id: int):
    try:
        entry = get_roadmap_history_entry(history_id, user_id)
        if not entry:
            raise HTTPException(status_code=404, detail="History entry not found")
        return entry
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/history/{user_id}/{history_id}/restore")
def restore_roadmap(user_id: str, history_id: int):
    """
    Restores a past roadmap as the user's active roadmap.

    reset_progress=True since the roadmap structure changes relative to
    whatever was active a moment ago, so old indices can't be trusted. If
    this history entry has a "skill_progress" snapshot (captured when it
    was last active — see save_user_roadmap()'s archive step), it's
    reapplied right after the reset, so restoring an entry brings its own
    checklist back instead of starting blank.
    """
    lock = _get_user_lock(user_id)
    lock.acquire()
    try:
        restored = restore_roadmap_from_history(user_id, history_id)
        if not restored:
            raise HTTPException(status_code=404, detail="History entry not found")

        saved_progress = restored.get("skill_progress") or {}

        save_user_roadmap(
            user_id          = user_id,
            profile          = restored["profile"],
            skill_gap        = restored["skill_gap"],
            market_data      = restored["market_data"],
            roadmap          = restored["roadmap"],
            explanation      = restored["explanation"],
            recommended_jobs = [],
            reset_progress   = True
        )

        if saved_progress:
            save_skill_progress(user_id, saved_progress)
            restored_count = sum(len(v) for v in saved_progress.values())
            print(f"[API] Reinstated {restored_count} tracked skill statuses "
                  f"from history entry {history_id} for {user_id}")

        print(f"[API] Roadmap history entry {history_id} restored for {user_id}: "
              f"{restored.get('target_role', '?')}")
        return {
            **restored,
            "recommended_jobs": [],
            "skill_progress": saved_progress,
        }

    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        lock.release()