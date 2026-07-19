# backend/utils/locks.py
# Single, shared per-user lock registry. Every module that reads-modifies-
# writes a user's roadmap or progress data (analyze.py's /run,
# /update-profile, /update-target, /sync-skill-completion,
# /history/.../restore, and progress.py's /save, whose write path also
# triggers database.py's own _sync_progress_with_known_skills
# read-modify-write) imports get_user_lock from here, so they all
# serialize against the exact same lock object per user.

import threading

_user_locks: dict = {}
_user_locks_guard = threading.Lock()


def get_user_lock(user_id: str) -> threading.Lock:
    with _user_locks_guard:
        if user_id not in _user_locks:
            _user_locks[user_id] = threading.Lock()
        return _user_locks[user_id]