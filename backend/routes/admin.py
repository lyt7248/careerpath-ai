import sys, os, json
BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from utils.database import get_connection, init_db

router = APIRouter()

def require_admin(admin_id: str):
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute("SELECT role FROM users WHERE user_id = ?", (admin_id,))
    row = c.fetchone()
    conn.close()
    if not row or row[0] != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")


def _safe_count(path: str, key: str) -> int:
    """
    Returns the number of entries under `key` in the JSON file at `path`.
    Returns 0 if the file is missing, unreadable, or malformed, so a
    corrupted data source degrades the stats dashboard to a 0 count
    rather than crashing the whole /stats endpoint.
    """
    if not os.path.exists(path):
        return 0
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return len(d.get(key, []))
    except Exception as e:
        print(f"[WARN] Could not read {path} for stats: {type(e).__name__}: {e}")
        return 0


@router.get("/health")
def health_check():
    return {"status": "running", "backend": "FastAPI", "agents": 6}


@router.get("/stats")
def get_stats(admin_id: str):
    require_admin(admin_id)
    init_db()
    conn = get_connection()
    c    = conn.cursor()

    # FIX: this used to be a plain COUNT(*) over `users`, which counted the
    # admin account itself as a "user" — a dashboard meant to track end-user
    # adoption shouldn't show "1 Users" when that one account is the admin.
    # total_admins already exists as its own stat, so exclude admins here.
    c.execute("SELECT COUNT(*) FROM users WHERE role != 'admin'")
    total_users = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
    total_admins = c.fetchone()[0]

    # FIX: this used to be a plain COUNT(*) over `user_roadmaps`, with no
    # join back to `users` at all. That meant a roadmap row belonging to a
    # user_id that no longer exists in `users` (e.g. an account removed
    # directly from the DB rather than through DELETE /admin/users/{id},
    # which cascades correctly — see delete_user() below) was still counted
    # forever as an "active" roadmap, with no account anywhere in the User
    # Management table to explain it. Joining against `users` — and
    # excluding admins, to match total_users above — makes this an honest
    # count of roadmaps that actually belong to a real, current end-user.
    c.execute("""
        SELECT COUNT(*) FROM user_roadmaps r
        JOIN users u ON u.user_id = r.user_id
        WHERE u.role != 'admin'
    """)
    total_roadmaps = c.fetchone()[0]

    # Surfaced separately so orphaned rows are visible instead of silently
    # folded into (or silently excluded from) the headline number above.
    c.execute("""
        SELECT COUNT(*) FROM user_roadmaps r
        WHERE NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id = r.user_id)
    """)
    orphaned_roadmaps = c.fetchone()[0]

    conn.close()

    db_path = os.path.join(BACKEND, "data", "careerpath.db")
    db_size_kb = round(os.path.getsize(db_path) / 1024, 1) \
                 if os.path.exists(db_path) else 0

    skills_path = os.path.join(BACKEND, "data", "role_skills.json")
    jobs_path   = os.path.join(BACKEND, "data", "ict_jobs.json")
    total_roles = _safe_count(skills_path, "roles")
    total_jobs  = _safe_count(jobs_path, "jobs")

    return {
        "total_users":       total_users,
        "total_admins":      total_admins,
        "total_roadmaps":    total_roadmaps,
        "orphaned_roadmaps": orphaned_roadmaps,
        "db_size_kb":        db_size_kb,
        "total_roles":       total_roles,
        "total_jobs":        total_jobs,
        "agents": [
            "Profile Agent", "Skill Gap Agent", "Market Intelligence",
            "Roadmap Agent", "Explainability Agent", "Job Recommender"
        ]
    }


@router.get("/users")
def list_all_users(admin_id: str):
    require_admin(admin_id)
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute("""
        SELECT u.user_id, u.name, u.email, u.role, u.created_at,
               r.profile_json, r.saved_at
        FROM users u
        LEFT JOIN user_roadmaps r ON u.user_id = r.user_id
        ORDER BY u.created_at DESC
    """)
    rows = c.fetchall()
    conn.close()
    users = []
    for row in rows:
        profile = {}
        if row[5]:
            try: profile = json.loads(row[5])
            except: pass
        users.append({
            "user_id":     row[0],
            "name":        row[1],
            "email":       row[2],
            "role":        row[3],
            "created_at":  row[4],
            "target_role": profile.get("target_role", "—"),
            "has_roadmap": bool(row[5]),
            "saved_at":    row[6]
        })
    return {"users": users}


@router.delete("/users/{user_id}")
def delete_user(user_id: str, admin_id: str):
    require_admin(admin_id)
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute("DELETE FROM user_roadmaps WHERE user_id = ?", (user_id,))
    c.execute("DELETE FROM users WHERE user_id = ?",         (user_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted", "user_id": user_id}


# NEW — one-off cleanup for roadmap rows whose user_id no longer exists in
# `users` (see orphaned_roadmaps above). Safe to call any time: it only ever
# deletes rows with no matching user, never touches roadmaps tied to a real
# account. This is what actually clears the stray "1" you saw on the
# dashboard when the account it belonged to had already been removed
# outside of DELETE /admin/users/{user_id}.
@router.post("/cleanup-orphaned-roadmaps")
def cleanup_orphaned_roadmaps(admin_id: str):
    require_admin(admin_id)
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute("""
        DELETE FROM user_roadmaps
        WHERE user_id NOT IN (SELECT user_id FROM users)
    """)
    deleted = c.rowcount
    conn.commit()
    conn.close()
    return {"status": "cleaned", "deleted_count": deleted}


# ---------- Refresh embeddings (Phase 3) ----------
# NOTE: adjust this import if vector_store.py actually lives somewhere other
# than backend/retrieval/ — e.g. backend/utils/vector_store.py.
@router.post("/refresh-embeddings")
def refresh_embeddings(admin_id: str):
    require_admin(admin_id)
    try:
        from retrieval.vector_store import build_vector_store
    except ImportError:
        try:
            from utils.vector_store import build_vector_store
        except ImportError as e:
            raise HTTPException(
                status_code=500,
                detail=(
                    "Could not import build_vector_store, check where "
                    f"vector_store.py lives in your backend. ({e})"
                )
            )
    try:
        collection = build_vector_store()
        try:
            roles_indexed = collection.count()
        except Exception:
            roles_indexed = None
        return {
            "status":        "refreshed",
            "roles_indexed": roles_indexed,
            "refreshed_at":  datetime.now(timezone.utc).isoformat()
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Embedding refresh failed: {type(e).__name__}: {str(e)}"
        )