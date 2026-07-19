"""
routes/courses.py

Small standalone router exposing a live Coursera link lookup, for any
part of the frontend that displays a course name but doesn't go through
the Roadmap Agent's resource pipeline (e.g. a course mentioned on the
Dashboard or Job Recommender pages).
"""

from fastapi import APIRouter, Query
from utils.course_links import build_coursera_link

router = APIRouter()


@router.get("/link")
def get_course_link(name: str = Query(..., min_length=1, description="Course name to link to")):
    """
    Returns a live, guaranteed-valid Coursera link for the given course name.

    Example: GET /api/courses/link?name=SQL for Data Science (Beginner)
    """
    return {
        "name": name,
        "link": build_coursera_link(name)
    }