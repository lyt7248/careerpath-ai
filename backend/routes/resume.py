# backend/routes/resume.py
# Wires the existing resume_extractor.py utility + Profile Agent into a real
# FastAPI endpoint. Onboarding Step 1 and the future "Update Goals" page both
# call this.
#
# Destination in your project: backend/routes/resume.py
# Assumes resume_extractor.py lives at backend/utils/resume_extractor.py —
# if you've placed it elsewhere (e.g. backend/agents/), just fix the import below.

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tempfile
import traceback

from fastapi import APIRouter, UploadFile, File, HTTPException

from utils.resume_extractor import extract_text_from_pdf, extract_text_from_docx
from agents.profile_agent import run_profile_agent

router = APIRouter()

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc"}
MAX_SIZE_BYTES = 5 * 1024 * 1024  # 5MB — matches the original onboarding wireframe limit


@router.post("/parse")
async def parse_resume(file: UploadFile = File(...)):
    """
    Accepts a PDF/DOCX resume, extracts its text, and runs that text through
    the existing Profile Agent to return a structured profile
    (target_role, current_skills, experience_years, education, ...).

    Privacy note: the uploaded file is written to a temp path only for the
    duration of text extraction, then deleted immediately — it is never
    saved to disk long-term or written to the database.
    """
    filename = file.filename or ""
    ext = os.path.splitext(filename)[1].lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF and DOCX/DOC files are supported."
        )

    contents = await file.read()

    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")

    if len(contents) > MAX_SIZE_BYTES:
        raise HTTPException(
            status_code=400,
            detail="File is too large — please upload a resume under 5MB."
        )

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(contents)
            tmp_path = tmp.name

        print(f"\n[API] /resume/parse called — file: {filename} ({len(contents)} bytes)")

        if ext == ".pdf":
            text = extract_text_from_pdf(tmp_path)
        else:
            text = extract_text_from_docx(tmp_path)

        if not text or not text.strip():
            raise HTTPException(
                status_code=422,
                detail=(
                    "Couldn't read any text from this file , it may be a "
                    "scanned or image-based document. Try the manual entry "
                    "option instead."
                )
            )

        print(f"[API] /resume/parse — extracted {len(text)} characters, running Profile Agent...")
        profile = run_profile_agent(text)
        print(
            f"[API] /resume/parse — parsed target_role="
            f"{profile.get('target_role')}, "
            f"skills={len(profile.get('current_skills', []))}"
        )

        return {"parsed": profile}

    except HTTPException:
        raise
    except Exception as e:
        print(f"\n[ERROR] /resume/parse: {type(e).__name__}: {e}")
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Resume parsing failed: {type(e).__name__}: {str(e)}"
        )
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)