# backend/utils/locks.py
# Single, shared per-user lock registry. Previously analyze.py and
# progress.py each defined their OWN separate _user_locks dictionary, so a
# lock acquired in one module gave no protection at all against a
# concurrent request running through the other — two different lock
# objects guarding the same underlying skill_progress_json state. Every
# module that reads-modifies-writes a user's roadmap or progress data
# (analyze.py's /run, /update-profile, /update-target,
# /sync-skill-completion, /history/.../restore, and progress.py's /save,
# whose write path also triggers database.py's own
# _sync_progress_with_known_skills read-modify-write) must import
# get_user_lock from HERE, not define its own, so they all serialize
# against the exact same lock object per user.

import threading

_user_locks: dict = {}
_user_locks_guard = threading.Lock()


def get_user_lock(user_id: str) -> threading.Lock:
    with _user_locks_guard:
        if user_id not in _user_locks:
            _user_locks[user_id] = threading.Lock()
        return _user_locks[user_id]
    
    