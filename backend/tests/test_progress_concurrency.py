# tests/test_progress_concurrency.py
# Regression test for KD-01: two near-simultaneous progress saves for the
# same user must not lose one of them.

import threading
from fastapi.testclient import TestClient
from main import app
from utils.database import save_user_roadmap

client = TestClient(app)


def test_concurrent_progress_saves_dont_lose_an_update():
    uid = "test_user_kd01"

    # save_skill_progress() only performs an UPDATE, never an INSERT, so a
    # user_roadmaps row must already exist for this user_id before /save
    # can persist anything — exactly like a real user, who only reaches the
    # Tracker after completing Onboarding (which creates this row). Without
    # this, both save calls below silently affect zero rows.
    save_user_roadmap(
        user_id=uid, profile={}, skill_gap={}, market_data={},
        roadmap={}, explanation={}, recommended_jobs=[]
    )

    results = []

    def save_sql():
        r = client.post("/api/progress/save", json={
            "user_id": uid,
            "progress": {"0": {"0": "in_progress"}},
            "completed_count": 0,
            "total_count": 2
        })
        results.append(r.status_code)

    def save_excel():
        r = client.post("/api/progress/save", json={
            "user_id": uid,
            "progress": {"0": {"1": "completed"}},
            "completed_count": 1,
            "total_count": 2
        })
        results.append(r.status_code)

    # Real threads, fired together — the earlier version of this test only
    # sent sequential calls, which doesn't actually exercise concurrency.
    t1 = threading.Thread(target=save_sql)
    t2 = threading.Thread(target=save_excel)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert all(code == 200 for code in results)

    result = client.get(f"/api/progress/load/{uid}").json()
    assert result["0"]["0"] == "in_progress"
    assert result["0"]["1"] == "completed"