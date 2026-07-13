# backend/routes/compare.py
# Compare 2 Roles — runs the Skill Gap Agent against the SAME current_skills
# for two different target roles, sharing one embedding cache across both
# calls so identical skill strings aren't re-encoded twice.
#
# Destination: backend/routes/compare.py

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import json
import traceback
from typing import List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from agents.skill_gap_agent import run_skill_gap_agent

router = APIRouter()

ROLES_PATH = "data/role_skills.json"
_roles_cache = None


def load_roles_data() -> dict:
    global _roles_cache
    if _roles_cache is not None:
        return _roles_cache
    if not os.path.exists(ROLES_PATH):
        raise FileNotFoundError(f"{ROLES_PATH} not found")
    with open(ROLES_PATH, encoding="utf-8") as f:
        _roles_cache = json.load(f)
    return _roles_cache


class CompareRequest(BaseModel):
    current_skills: List[str]
    role_a:         str
    role_b:         str


@router.post("/roles")
def compare_roles(req: CompareRequest):
    try:
        roles_data = load_roles_data()
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not req.role_a or not req.role_b:
        raise HTTPException(status_code=400, detail="Both role_a and role_b are required.")

    # One cache shared across both calls — current_skills is identical for
    # both, so this avoids re-encoding the same strings twice.
    embedding_cache = {}

    try:
        result_a = run_skill_gap_agent(
            {"current_skills": req.current_skills, "target_role": req.role_a},
            roles_data, embedding_cache
        )
        result_b = run_skill_gap_agent(
            {"current_skills": req.current_skills, "target_role": req.role_b},
            roles_data, embedding_cache
        )
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {str(e)}")

    if result_a.get("error"):
        raise HTTPException(status_code=404, detail=result_a["error"])
    if result_b.get("error"):
        raise HTTPException(status_code=404, detail=result_b["error"])

    return {"role_a": result_a, "role_b": result_b}


@router.get("/available-roles")
def available_roles():
    """Returns the list of role titles known to the skill knowledge base,
    so the frontend dropdowns never drift out of sync with role_skills.json."""
    try:
        roles_data = load_roles_data()
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"roles": [r["title"] for r in roles_data.get("roles", [])]}