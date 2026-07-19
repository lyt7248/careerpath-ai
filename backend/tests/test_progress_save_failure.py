"""
backend/tests/test_progress_save_failure.py

Tests progress.py's save_progress() endpoint: a database-level failure
during the save should return a clean, controlled 500 error (via
HTTPException) rather than surfacing as an unhandled crash, and the
per-user lock must still release correctly even when the save fails
partway through.

Run from backend/:
    python -m pytest tests/test_progress_save_failure.py -v
"""

import pytest
from fastapi import HTTPException
from routes import progress as progress_module


class FakeRequest:
    """Minimal stand-in for progress.ProgressRequest, avoiding the need
    to construct a real pydantic model just for this test."""
    def __init__(self, user_id="test_user", progress=None, total_count=0):
        self.user_id = user_id
        self.progress = progress or {"1": {"Python": "completed"}}
        self.total_count = total_count


def test_save_progress_failure_returns_clean_500(monkeypatch):
    """A database-level failure during save should raise HTTPException(500),
    not an unhandled exception."""

    def failing_save(user_id, data):
        raise RuntimeError("simulated disk failure")

    monkeypatch.setattr(progress_module, "load_skill_progress", lambda uid: {})
    monkeypatch.setattr(progress_module, "save_skill_progress", failing_save)

    req = FakeRequest()

    with pytest.raises(HTTPException) as exc_info:
        progress_module.save_progress(req)

    assert exc_info.value.status_code == 500
    assert "simulated disk failure" in exc_info.value.detail


def test_save_progress_lock_releases_even_on_failure(monkeypatch):
    """The per-user lock must still release correctly when the save fails
    partway through -- a failure here should never leave a user's lock
    permanently held, which would block all future saves for that user."""

    def failing_save(user_id, data):
        raise RuntimeError("simulated disk failure")

    monkeypatch.setattr(progress_module, "load_skill_progress", lambda uid: {})
    monkeypatch.setattr(progress_module, "save_skill_progress", failing_save)

    req = FakeRequest(user_id="lock_test_user")

    with pytest.raises(HTTPException):
        progress_module.save_progress(req)

    # If the lock didn't release, a second call for the same user would
    # hang indefinitely. Calling it again here (still failing, but that's
    # not what's being tested) proves the lock was released -- if it
    # weren't, this second call would deadlock and the test would time out
    # rather than complete.
    with pytest.raises(HTTPException):
        progress_module.save_progress(req)


def test_save_progress_success_path_unaffected(monkeypatch):
    """The try/except around the save must not change behaviour on the
    success path -- a normal save should still work exactly as before."""

    saved = {}

    def real_save(user_id, data):
        saved["data"] = data

    snapshot_calls = []

    def real_snapshot(user_id, completed, total):
        snapshot_calls.append((completed, total))

    monkeypatch.setattr(progress_module, "load_skill_progress", lambda uid: {})
    monkeypatch.setattr(progress_module, "save_skill_progress", real_save)
    monkeypatch.setattr(progress_module, "save_checklist_snapshot", real_snapshot)

    req = FakeRequest(
        progress={"1": {"Python": "completed", "SQL": "in_progress"}},
        total_count=5,
    )
    result = progress_module.save_progress(req)

    assert result == {"status": "saved"}
    assert saved["data"] == {"1": {"Python": "completed", "SQL": "in_progress"}}
    assert snapshot_calls == [(1, 5)]