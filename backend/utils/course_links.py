"""
course_links.py

Builds a live, guaranteed-valid Coursera link for a given course name.

Background: Coursera's public Catalog API (api.coursera.org/api/courses.v1)
exposes a "search" finder in its documentation, but as of testing during
FYP development it returns a routing error ("finder 'search' not
implemented"), consistent with the API's documented beta status (subject
to change without notice). The "by Slug" finder does work, but requires
already knowing a course's slug -- which is not stored in this project's
static courses_master.json dataset.

Rather than depend on an unstable third-party endpoint or require manual
slug curation, this module deterministically builds a Coursera *search
results* URL from the course name already present in the dataset. This
guarantees a real, working, live link to Coursera for every recommended
course, with zero API calls and zero risk of breakage if Coursera's API
changes again.
"""

import urllib.parse

COURSERA_SEARCH_BASE = "https://www.coursera.org/search"


def build_coursera_link(course_name: str) -> str:
    """
    Build a live Coursera search URL for the given course name.

    Args:
        course_name: The course title, e.g. "SQL for Data Science (Beginner)"

    Returns:
        A fully-formed, clickable Coursera URL. Always returns a valid
        URL even for an empty string (falls back to the bare search page).
    """
    if not course_name:
        return COURSERA_SEARCH_BASE

    query = urllib.parse.quote_plus(course_name.strip())
    return f"{COURSERA_SEARCH_BASE}?query={query}"