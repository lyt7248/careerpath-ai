# backend/utils/database.py
# Updated with role-based user support + saved jobs (Phase 3)
# + roadmap history (view + restore)

import sqlite3
import hashlib
import uuid
import json
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                       "..", "data", "careerpath.db")


def get_connection():
    return sqlite3.connect(DB_PATH)


def init_db():
    conn = get_connection()
    c    = conn.cursor()

    # Users table with role column
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id    TEXT UNIQUE,
            name       TEXT,
            email      TEXT UNIQUE,
            password   TEXT,
            role       TEXT DEFAULT 'user',
            created_at TEXT
        )
    """)

    # Add role column if upgrading from old schema
    try:
        c.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")
    except Exception:
        pass  # Column already exists

    # Roadmaps table
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_roadmaps (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id               TEXT,
            profile_json          TEXT,
            skill_gap_json        TEXT,
            market_data_json      TEXT,
            roadmap_json          TEXT,
            explanation_json      TEXT,
            recommended_jobs_json TEXT,
            skill_progress_json   TEXT,
            saved_at              TEXT
        )
    """)

    # Saved/bookmarked jobs (Phase 3)
    c.execute("""
        CREATE TABLE IF NOT EXISTS saved_jobs (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id   TEXT,
            job_id    TEXT,
            job_json  TEXT,
            saved_at  TEXT,
            UNIQUE(user_id, job_id)
        )
    """)

    # Skill gap history snapshots (Phase 5, original) — one row per
    # analysis run. Kept as-is; no longer shown on Tracker but still
    # functional in case it's useful elsewhere later.
    c.execute("""
        CREATE TABLE IF NOT EXISTS progress_history (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id         TEXT,
            target_role     TEXT,
            gap_percentage  INTEGER,
            matched_count   INTEGER,
            total_required  INTEGER,
            snapshot_at     TEXT
        )
    """)

    # Roadmap checklist completion history (Phase 5, switched) — one row
    # per checklist toggle on the Tracker page, tracking the OTHER kind of
    # progress: how many roadmap skills you've manually ticked off, distinct
    # from the AI-assessed skill_gap_percentage above.
    c.execute("""
        CREATE TABLE IF NOT EXISTS checklist_progress_history (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id               TEXT,
            completed_count       INTEGER,
            total_count           INTEGER,
            completion_percentage INTEGER,
            snapshot_at           TEXT
        )
    """)

    # NEW — Roadmap history (view + restore). One row per genuinely new
    # roadmap structure (onboarding, Update Goals retake, Set as Target).
    # Does NOT include recommended_jobs_json — those are large and can be
    # regenerated on demand when the user visits the Jobs page.
    # This table powers the Roadmap History page and the restore feature.
    c.execute("""
        CREATE TABLE IF NOT EXISTS roadmap_history (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id          TEXT NOT NULL,
            target_role      TEXT,
            gap_percentage   INTEGER,
            phases_count     INTEGER,
            profile_json     TEXT,
            skill_gap_json   TEXT,
            market_data_json TEXT,
            roadmap_json     TEXT,
            explanation_json TEXT,
            skill_progress_json TEXT,
            saved_at         TEXT
        )
    """)

    # Add skill_progress_json column if upgrading from a pre-existing
    # roadmap_history table that predates this column (see save_user_roadmap
    # below — this is what lets a restore bring back the Tracker checklist
    # instead of always zeroing it).
    try:
        c.execute("ALTER TABLE roadmap_history ADD COLUMN skill_progress_json TEXT")
    except Exception:
        pass  # Column already exists

    # Password reset tokens — one row per reset request. Tokens expire
    # after 1 hour and are single-use (used=1 once consumed). Previous
    # tokens for the same email are invalidated on each new request so
    # only the latest link is ever valid.
    c.execute("""
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            email      TEXT NOT NULL,
            token      TEXT UNIQUE NOT NULL,
            expires_at TEXT NOT NULL,
            used       INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def register_user(name: str, email: str, password: str,
                  role: str = "user"):
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        user_id       = str(uuid.uuid4())[:8].upper()
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        c.execute(
            "INSERT INTO users "
            "(user_id, name, email, password, role, created_at)"
            " VALUES (?, ?, ?, ?, ?, datetime('now'))",
            (user_id, name, email, password_hash, role)
        )
        conn.commit()
        return {
            "user_id": user_id,
            "name":    name,
            "email":   email,
            "role":    role
        }
    except Exception:
        conn.rollback()
        return None
    finally:
        conn.close()


def login_user(email: str, password: str):
    # FIXED: body now wrapped in try/except/finally, matching the pattern
    # register_user() already uses. Previously conn.close() was only called
    # on the success/no-match paths — a database failure during the SELECT
    # would propagate uncaught and leak the connection.
    # On a DB-level failure the sentinel "db_error" is returned so that
    # auth.py's /login route can distinguish a server fault (500) from a
    # genuine credentials mismatch (401).
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        c.execute(
            "SELECT user_id, name, email, role FROM users"
            " WHERE email = ? AND password = ?",
            (email, password_hash)
        )
        row = c.fetchone()
        if not row:
            return None
        return {
            "user_id": row[0],
            "name":    row[1],
            "email":   row[2],
            "role":    row[3] if row[3] else "user"
        }
    except Exception as e:
        print(f"[ERROR] login_user database failure: {type(e).__name__}: {e}")
        return "db_error"
    finally:
        conn.close()


def get_all_users():
    """Admin only — return all users."""
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute("SELECT user_id, name, email, role, created_at FROM users")
    rows = c.fetchall()
    conn.close()
    return [
        {"user_id": r[0], "name": r[1],
         "email": r[2], "role": r[3], "created_at": r[4]}
        for r in rows
    ]


def save_user_roadmap(user_id, profile, skill_gap, market_data,
                      roadmap, explanation, recommended_jobs,
                      reset_progress: bool = False):
    """
    reset_progress=True clears skill_progress_json (the Tracker's per-skill
    checklist state) and the checklist_progress_history table for this
    user. Use this whenever the ROADMAP STRUCTURE itself is genuinely new
    (initial onboarding, Update Goals retake, switching target role via
    "Set as Target") — the old progress data's phase/skill array indices
    point at a completely different roadmap and would otherwise show
    misleading checkmarks against the wrong skills. Leave it False for
    saves that keep the SAME roadmap (Profile career-field edits, skill
    completion syncing) — those should never touch Tracker progress.
    """
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute(
        "SELECT id, skill_progress_json FROM user_roadmaps WHERE user_id = ?",
        (user_id,)
    )
    existing = c.fetchone()

    # FIX: before this save wipes skill_progress_json (below), archive
    # whatever had actually been completed onto the MOST RECENT
    # roadmap_history row for this user — that row is the history entry for
    # the exact roadmap structure this progress was tracked against (it was
    # created the last time reset_progress fired, i.e. when this roadmap
    # became active). Previously this progress was simply discarded with no
    # snapshot anywhere, so restoring a past roadmap could never bring back
    # what had been ticked off, even when restoring back to the very
    # structure the progress belonged to. Restoring can now reinstate it —
    # see restore_roadmap_from_history()/the /restore route in analyze.py.
    if reset_progress and existing and existing[1]:
        outgoing_progress_json = existing[1]
        try:
            if outgoing_progress_json and json.loads(outgoing_progress_json):
                c.execute(
                    "SELECT id FROM roadmap_history WHERE user_id = ? "
                    "ORDER BY saved_at DESC, id DESC LIMIT 1",
                    (user_id,)
                )
                last_hist = c.fetchone()
                if last_hist:
                    c.execute(
                        "UPDATE roadmap_history SET skill_progress_json = ? WHERE id = ?",
                        (outgoing_progress_json, last_hist[0])
                    )
        except (json.JSONDecodeError, TypeError):
            pass  # nothing meaningful to archive
        except Exception as e:
            print(f"[WARN] Could not archive outgoing progress into roadmap_history: {e}")

    if existing:
        c.execute(
            "UPDATE user_roadmaps SET "
            "profile_json=?, skill_gap_json=?, market_data_json=?,"
            "roadmap_json=?, explanation_json=?, recommended_jobs_json=?,"
            "saved_at=datetime('now') WHERE user_id=?",
            (
                json.dumps(profile),
                json.dumps(skill_gap),
                json.dumps(market_data),
                json.dumps(roadmap),
                json.dumps(explanation),
                json.dumps(recommended_jobs),
                user_id
            )
        )
    else:
        c.execute(
            "INSERT INTO user_roadmaps "
            "(user_id, profile_json, skill_gap_json, market_data_json,"
            " roadmap_json, explanation_json, recommended_jobs_json, saved_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))",
            (
                user_id,
                json.dumps(profile),
                json.dumps(skill_gap),
                json.dumps(market_data),
                json.dumps(roadmap),
                json.dumps(explanation),
                json.dumps(recommended_jobs)
            )
        )

    if reset_progress:
        c.execute(
            "UPDATE user_roadmaps SET skill_progress_json = ? WHERE user_id = ?",
            (json.dumps({}), user_id)
        )
        c.execute("DELETE FROM checklist_progress_history WHERE user_id = ?", (user_id,))

    conn.commit()
    conn.close()

    # Universal safety net: whenever a roadmap is saved — no matter which
    # endpoint triggered it (onboarding, Profile edit, Update Goals, Set as
    # Target, Tracker skill-completion sync) — auto-mark any roadmap item
    # whose name matches something already in current_skills as "completed"
    # in the Tracker progress, regardless of which phase or tag (core /
    # advanced / soft / growth) it's in. The roadmap's STRUCTURE stays
    # completely untouched (so Tracker indices never break) — only the
    # completion STATUS gets reconciled. This is what keeps the Tracker
    # honest when a skill becomes known through some path other than
    # directly ticking that exact roadmap item (e.g. the goals-extraction
    # feature, a Profile edit, or completing a different roadmap item that
    # happens to also satisfy this one).
    try:
        _sync_progress_with_known_skills(user_id, profile, roadmap)
    except Exception as e:
        print(f"[WARN] Could not auto-sync progress with known skills: {e}")

    # Phase 5 — record a skill-gap snapshot every time a roadmap is saved
    # (initial analysis, Profile career-field edits, or Update Goals retake).
    # This is what powers the trend chart — every analysis run adds a new
    # row here instead of overwriting anything.
    try:
        gap_pct        = skill_gap.get("gap_percentage")
        matched_count  = len(skill_gap.get("matched_skills", []) or [])
        missing_count  = len(skill_gap.get("missing_required_skills", []) or [])
        total_required = matched_count + missing_count
        target_role    = profile.get("target_role", "")
        if gap_pct is not None:
            save_progress_snapshot(user_id, target_role, gap_pct, matched_count, total_required)
    except Exception as e:
        # Never let snapshot logging break the actual roadmap save.
        print(f"[WARN] Could not save progress_history snapshot: {e}")

    # Roadmap history: structural changes get a brand-new entry; everything
    # else keeps the MOST RECENT entry in sync rather than leaving it
    # untouched.
    #
    # FIX: previously only reset_progress=True saves ever touched
    # roadmap_history at all — adding a skill on the Profile page, or a
    # Tracker skill-completion sync, recalculated the ACTIVE gap/skills
    # correctly but left the latest history row frozen at whatever it was
    # when that structural version was first created. That meant: restore
    # "your current version" later and you'd silently roll back every
    # skill you'd added since, because the history entry never knew they
    # existed. Non-structural saves now update that same row's content in
    # place (see sync_latest_roadmap_history below) instead of leaving it
    # stale, while still never creating a new row for them — the "one row
    # per genuinely new structure" invariant is unchanged.
    if reset_progress:
        try:
            save_roadmap_history(
                user_id, profile, skill_gap, market_data, roadmap, explanation
            )
        except Exception as e:
            # Never let history logging break the actual roadmap save.
            print(f"[WARN] Could not save roadmap history entry: {e}")
    else:
        try:
            sync_latest_roadmap_history(
                user_id, profile, skill_gap, market_data, roadmap, explanation
            )
        except Exception as e:
            print(f"[WARN] Could not sync latest roadmap history entry: {e}")

    return True


def _sync_progress_with_known_skills(user_id: str, profile: dict, roadmap: dict):
    # FIX: this only ever checked current_skills, never certifications — so
    # a certification the user already held (declared via Profile or
    # resume-extracted, sitting in profile.certifications) was NOT
    # auto-marked complete even when the roadmap suggested it as something
    # to earn, since "skills_to_learn" items deliberately mix certification
    # names in with real skills (see roadmap_agent.py) with no type tag.
    known_lc = {s.lower() for s in profile.get("current_skills", []) or []}
    known_lc |= {c.lower() for c in profile.get("certifications", []) or []}
    if not known_lc:
        return

    phases = (roadmap or {}).get("roadmap", []) or []
    if not phases:
        return

    progress = load_skill_progress(user_id) or {}
    changed = False

    for pi, phase in enumerate(phases):
        skills = phase.get("skills_to_learn", []) or []
        for si, skill in enumerate(skills):
            if not isinstance(skill, str):
                continue
            if skill.lower() in known_lc:
                pkey, skey = str(pi), str(si)
                if progress.get(pkey, {}).get(skey) != "completed":
                    progress.setdefault(pkey, {})[skey] = "completed"
                    changed = True

    if changed:
        save_skill_progress(user_id, progress)
        print(f"[DB] Auto-synced Tracker progress for {user_id}: "
              f"marked already-known skills/certifications as completed")


def save_progress_snapshot(user_id: str, target_role: str, gap_percentage: int,
                           matched_count: int, total_required: int):
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute(
        "INSERT INTO progress_history "
        "(user_id, target_role, gap_percentage, matched_count, total_required, snapshot_at) "
        "VALUES (?, ?, ?, ?, ?, datetime('now'))",
        (user_id, target_role, gap_percentage, matched_count, total_required)
    )
    conn.commit()
    conn.close()


def get_progress_history(user_id: str) -> list:
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute(
        "SELECT target_role, gap_percentage, matched_count, total_required, snapshot_at "
        "FROM progress_history WHERE user_id = ? ORDER BY snapshot_at ASC",
        (user_id,)
    )
    rows = c.fetchall()
    conn.close()
    return [
        {
            "target_role":     r[0],
            "gap_percentage":  r[1],
            "matched_count":   r[2],
            "total_required":  r[3],
            # SQLite's datetime('now') returns "YYYY-MM-DD HH:MM:SS" — not
            # strict ISO 8601 (no 'T', no 'Z'). Some JS engines parse this
            # leniently, but it's not guaranteed across all browsers, so
            # normalize it here rather than relying on frontend leniency.
            "snapshot_at":     (r[4] or "").replace(" ", "T") + "Z" if r[4] else r[4],
        }
        for r in rows
    ]


def load_user_roadmap(user_id: str):
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute(
        "SELECT profile_json, skill_gap_json, market_data_json,"
        "roadmap_json, explanation_json, recommended_jobs_json"
        " FROM user_roadmaps WHERE user_id = ?",
        (user_id,)
    )
    row = c.fetchone()
    conn.close()
    if not row:
        return None
    return {
        "profile":          json.loads(row[0] or "{}"),
        "skill_gap":        json.loads(row[1] or "{}"),
        "market_data":      json.loads(row[2] or "{}"),
        "roadmap":          json.loads(row[3] or "{}"),
        "explanation":      json.loads(row[4] or "{}"),
        "recommended_jobs": json.loads(row[5] or "[]")
    }


def save_checklist_snapshot(user_id: str, completed_count: int, total_count: int):
    """Called on every Tracker checklist toggle — captures roadmap
    completion progress over time, separate from the AI skill-gap history.

    Only persists a new row if completed_count is a new high-water mark for
    this user. Without this guard, toggling a skill back and forth (testing,
    correcting a misclick, switching to "In Progress") would log a new point
    every time, turning the trend chart into noise instead of a real record
    of progress — this keeps the table itself as the source of truth for
    "forward progress only," regardless of what called it or how."""
    init_db()
    conn = get_connection()
    c    = conn.cursor()

    c.execute(
        "SELECT completed_count FROM checklist_progress_history "
        "WHERE user_id = ? ORDER BY snapshot_at DESC, id DESC LIMIT 1",
        (user_id,)
    )
    last = c.fetchone()
    if last is not None and completed_count <= last[0]:
        conn.close()
        return

    pct = round((completed_count / total_count) * 100) if total_count > 0 else 0
    c.execute(
        "INSERT INTO checklist_progress_history "
        "(user_id, completed_count, total_count, completion_percentage, snapshot_at) "
        "VALUES (?, ?, ?, ?, datetime('now'))",
        (user_id, completed_count, total_count, pct)
    )
    conn.commit()
    conn.close()


def get_checklist_history(user_id: str) -> list:
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute(
        "SELECT completed_count, total_count, completion_percentage, snapshot_at "
        "FROM checklist_progress_history WHERE user_id = ? ORDER BY snapshot_at ASC",
        (user_id,)
    )
    rows = c.fetchall()
    conn.close()
    return [
        {
            "completed_count":        r[0],
            "total_count":            r[1],
            "completion_percentage":  r[2],
            # Normalize SQLite's "YYYY-MM-DD HH:MM:SS" to strict ISO 8601 —
            # same reasoning as get_progress_history above.
            "snapshot_at":            (r[3] or "").replace(" ", "T") + "Z" if r[3] else r[3],
        }
        for r in rows
    ]


def save_skill_progress(user_id: str, progress: dict):
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute("PRAGMA table_info(user_roadmaps)")
    cols = [r[1] for r in c.fetchall()]
    if "skill_progress_json" not in cols:
        c.execute(
            "ALTER TABLE user_roadmaps ADD COLUMN skill_progress_json TEXT"
        )
    c.execute(
        "UPDATE user_roadmaps SET skill_progress_json = ? WHERE user_id = ?",
        (json.dumps(progress), user_id)
    )
    conn.commit()
    conn.close()


def load_skill_progress(user_id: str) -> dict:
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute("PRAGMA table_info(user_roadmaps)")
    cols = [r[1] for r in c.fetchall()]
    if "skill_progress_json" not in cols:
        conn.close()
        return {}
    c.execute(
        "SELECT skill_progress_json FROM user_roadmaps WHERE user_id = ?",
        (user_id,)
    )
    row = c.fetchone()
    conn.close()
    if not row or not row[0]:
        return {}
    return json.loads(row[0])


def update_user(user_id: str, name: str = None, email: str = None,
                current_password: str = None, new_password: str = None):
    import hashlib
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        # Get current user
        c.execute(
            "SELECT user_id, name, email, password, role FROM users"
            " WHERE user_id = ?",
            (user_id,)
        )
        row = c.fetchone()
        if not row:
            return None

        current_hash = row[3]

        # If changing password, verify current password first
        if new_password:
            if not current_password:
                return "wrong_password"
            if hashlib.sha256(
                current_password.encode()
            ).hexdigest() != current_hash:
                return "wrong_password"
            # FIX: this authenticated change-password path previously had no
            # length check at all, unlike /auth/reset-password which enforces
            # 8 characters minimum. The frontend showed a "2 more characters
            # needed" hint but never actually blocked submission, so a
            # 6-character password went through silently. Mirror the same
            # 8-character minimum enforced by use_reset_token()'s caller.
            if len(new_password) < 8:
                return "password_too_short"

        # If changing email, check it is not taken
        if email and email != row[2]:
            c.execute(
                "SELECT id FROM users WHERE email = ? AND user_id != ?",
                (email, user_id)
            )
            if c.fetchone():
                return "email_taken"

        # Build update query
        updates = []
        params  = []

        if name:
            updates.append("name = ?")
            params.append(name)
        if email:
            updates.append("email = ?")
            params.append(email)
        if new_password:
            new_hash = hashlib.sha256(new_password.encode()).hexdigest()
            updates.append("password = ?")
            params.append(new_hash)

        if updates:
            params.append(user_id)
            c.execute(
                f"UPDATE users SET {', '.join(updates)} WHERE user_id = ?",
                params
            )
            conn.commit()

        # Return updated user
        c.execute(
            "SELECT user_id, name, email, role FROM users WHERE user_id = ?",
            (user_id,)
        )
        updated = c.fetchone()
        return {
            "user_id": updated[0],
            "name":    updated[1],
            "email":   updated[2],
            "role":    updated[3]
        }
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] update_user database failure: {type(e).__name__}: {e}")
        return "db_error"
    finally:
        conn.close()


def delete_user_roadmap(user_id: str):
    init_db()
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "DELETE FROM user_roadmaps WHERE user_id = ?",
        (user_id,)
    )
    conn.commit()
    conn.close()


# ---------- Roadmap History (NEW) ----------

def save_roadmap_history(user_id: str, profile: dict, skill_gap: dict,
                          market_data: dict, roadmap: dict, explanation: dict):
    """
    Insert one row into roadmap_history. Called automatically by
    save_user_roadmap() whenever reset_progress=True — i.e. on onboarding,
    Update Goals retake, and Set as Target. These are the three events that
    produce a genuinely new roadmap structure and are therefore the right
    trigger for creating a history entry.

    Not called on profile field edits or Tracker skill-completion syncs
    since those don't change the roadmap structure — see
    sync_latest_roadmap_history() below for how those stay non-stale
    without getting their own row.

    skill_progress_json starts NULL here on purpose — a freshly created
    roadmap has no completions yet. It gets filled in later, retroactively,
    by save_user_roadmap()'s "archive outgoing progress" step, right before
    THIS entry's roadmap is replaced by the next one.
    """
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        target_role  = profile.get("target_role", "")
        gap_pct      = skill_gap.get("gap_percentage")
        phases       = (roadmap or {}).get("roadmap", []) or []
        phases_count = len(phases)

        c.execute(
            "INSERT INTO roadmap_history "
            "(user_id, target_role, gap_percentage, phases_count, "
            " profile_json, skill_gap_json, market_data_json, "
            " roadmap_json, explanation_json, saved_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))",
            (
                user_id, target_role, gap_pct, phases_count,
                json.dumps(profile),
                json.dumps(skill_gap),
                json.dumps(market_data),
                json.dumps(roadmap),
                json.dumps(explanation),
            )
        )
        conn.commit()
        print(f"[DB] Roadmap history entry saved for {user_id}: "
              f"{target_role} ({gap_pct}% gap, {phases_count} phases)")
    except Exception as e:
        print(f"[ERROR] save_roadmap_history: {type(e).__name__}: {e}")
    finally:
        conn.close()


def sync_latest_roadmap_history(user_id: str, profile: dict, skill_gap: dict,
                                 market_data: dict, roadmap: dict, explanation: dict):
    """
    Keeps the MOST RECENT roadmap_history row's content in sync with
    non-structural saves — skill additions via the Profile page, and
    Tracker-driven skill-completion syncs — that don't warrant a new
    history entry of their own (the roadmap STRUCTURE hasn't changed).

    FIX: before this existed, only structural events (onboarding, Update
    Goals, Set as Target, restore) ever touched roadmap_history at all. So
    adding a skill on Profile correctly recalculated the ACTIVE gap and
    skill list, but the latest history row kept showing the OLD gap/skills
    from before that addition — frozen, with no idea the change ever
    happened. Restoring "your current version" later would then silently
    roll that addition back, since the entry it was restoring from had
    simply never been told about it. This keeps that entry's content
    current instead, without creating an extra row.

    Deliberately does NOT touch saved_at — the entry's date should still
    represent when this roadmap STRUCTURE first came into being, not when
    its content last changed. Also does not touch skill_progress_json,
    which is a separate concern already handled by the
    archive-outgoing-progress step in save_user_roadmap().

    No-ops quietly if this user has no history entry yet at all — shouldn't
    happen in practice, since onboarding always creates the first one
    before any non-structural save could occur.
    """
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        c.execute(
            "SELECT id FROM roadmap_history WHERE user_id = ? "
            "ORDER BY saved_at DESC, id DESC LIMIT 1",
            (user_id,)
        )
        last_hist = c.fetchone()
        if not last_hist:
            return  # nothing to sync yet — no structural entry exists

        target_role  = profile.get("target_role", "")
        gap_pct      = skill_gap.get("gap_percentage")
        phases       = (roadmap or {}).get("roadmap", []) or []
        phases_count = len(phases)

        c.execute(
            "UPDATE roadmap_history SET "
            "target_role=?, gap_percentage=?, phases_count=?, "
            "profile_json=?, skill_gap_json=?, market_data_json=?, "
            "roadmap_json=?, explanation_json=? WHERE id=?",
            (
                target_role, gap_pct, phases_count,
                json.dumps(profile),
                json.dumps(skill_gap),
                json.dumps(market_data),
                json.dumps(roadmap),
                json.dumps(explanation),
                last_hist[0],
            )
        )
        conn.commit()
        print(f"[DB] Synced latest roadmap history entry (id={last_hist[0]}) "
              f"for {user_id} after non-structural save: {gap_pct}% gap")
    except Exception as e:
        print(f"[ERROR] sync_latest_roadmap_history: {type(e).__name__}: {e}")
    finally:
        conn.close()


def get_roadmap_history(user_id: str) -> list:
    """
    Returns summary cards for the history list page — no full JSON blobs,
    just the fields needed to render the card and decide whether to expand.
    Sorted newest first.
    """
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute(
        "SELECT id, target_role, gap_percentage, phases_count, saved_at "
        "FROM roadmap_history WHERE user_id = ? ORDER BY saved_at DESC",
        (user_id,)
    )
    rows = c.fetchall()
    conn.close()
    return [
        {
            "id":             r[0],
            "target_role":    r[1],
            "gap_percentage": r[2],
            "phases_count":   r[3],
            "saved_at":       (r[4] or "").replace(" ", "T") + "Z" if r[4] else r[4],
        }
        for r in rows
    ]


def get_roadmap_history_entry(history_id: int, user_id: str) -> dict:
    """
    Returns the full data for one history entry. Used when the user expands
    a card to view its roadmap details, and by restore_roadmap_from_history()
    to rebuild the active roadmap.

    Now also returns "skill_progress" — the Tracker checklist state that was
    active the last time THIS roadmap structure was replaced (see the
    "archive outgoing progress" step in save_user_roadmap()). It's {} for
    entries that never had a chance to accumulate progress before being
    replaced, and for entries saved before this field existed.

    The user_id guard ensures users can only read their own history entries.
    """
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        c.execute(
            "SELECT id, target_role, gap_percentage, phases_count, "
            "profile_json, skill_gap_json, market_data_json, "
            "roadmap_json, explanation_json, skill_progress_json, saved_at "
            "FROM roadmap_history WHERE id = ? AND user_id = ?",
            (history_id, user_id)
        )
        row = c.fetchone()
        if not row:
            return None
        return {
            "id":             row[0],
            "target_role":    row[1],
            "gap_percentage": row[2],
            "phases_count":   row[3],
            "profile":        json.loads(row[4] or "{}"),
            "skill_gap":      json.loads(row[5] or "{}"),
            "market_data":    json.loads(row[6] or "{}"),
            "roadmap":        json.loads(row[7] or "{}"),
            "explanation":    json.loads(row[8] or "{}"),
            "skill_progress": json.loads(row[9]) if row[9] else {},
            "recommended_jobs": [],   # not stored; refreshed when user visits Jobs
            "saved_at":       (row[10] or "").replace(" ", "T") + "Z" if row[10] else row[10],
        }
    except Exception as e:
        print(f"[ERROR] get_roadmap_history_entry: {type(e).__name__}: {e}")
        return None
    finally:
        conn.close()


def restore_roadmap_from_history(user_id: str, history_id: int) -> dict:
    """
    Makes a past roadmap the user's active roadmap.
    Returns the restored data dict (same shape as load_user_roadmap(), plus
    "skill_progress"), or None if the entry is not found.

    The caller (analyze.py's restore route) then calls save_user_roadmap()
    with reset_progress=True, which:
      - Replaces the active roadmap in user_roadmaps
      - Resets Tracker progress (old phase/skill indices no longer apply)
      - Auto-syncs already-known skills as completed
      - Saves a NEW history entry recording the restore event, so the full
        chain of roadmap changes is visible in the history list
    It then applies the returned "skill_progress" (if any) on top of that
    reset, so a restore brings back the checklist state this exact roadmap
    structure had last time, instead of always starting from zero.
    """
    return get_roadmap_history_entry(history_id, user_id)


# ---------- Saved / bookmarked jobs (Phase 3) ----------

def save_job(user_id: str, job: dict):
    """Bookmark a job for a user. Stores the full job snapshot as JSON so
    it still displays correctly even if the underlying dataset changes later."""
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    job_id = str(job.get("job_id", ""))
    if not job_id:
        conn.close()
        raise ValueError("job.job_id is required to save a job")
    c.execute(
        "INSERT OR IGNORE INTO saved_jobs (user_id, job_id, job_json, saved_at) "
        "VALUES (?, ?, ?, datetime('now'))",
        (user_id, job_id, json.dumps(job))
    )
    conn.commit()
    conn.close()
    return True


def list_saved_jobs(user_id: str) -> list:
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute(
        "SELECT job_id, job_json, saved_at FROM saved_jobs "
        "WHERE user_id = ? ORDER BY saved_at DESC",
        (user_id,)
    )
    rows = c.fetchall()
    conn.close()
    jobs = []
    for job_id, job_json, saved_at in rows:
        try:
            job = json.loads(job_json or "{}")
        except json.JSONDecodeError:
            job = {"job_id": job_id}
        job["saved_at"] = saved_at
        jobs.append(job)
    return jobs


def delete_saved_job(user_id: str, job_id: str):
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    c.execute(
        "DELETE FROM saved_jobs WHERE user_id = ? AND job_id = ?",
        (user_id, str(job_id))
    )
    conn.commit()
    conn.close()
    return True


# ---------- Password Reset Tokens ----------

def create_reset_token(email: str) -> str | None:
    """
    Generates a secure single-use password reset token for the given email.
    Returns the token string if the email is registered, or None if not found.

    Any previous unused tokens for this email are invalidated first, so only
    the most recently requested link is ever valid — prevents confusion if the
    user clicks an old link after requesting a fresh one.
    """
    import secrets
    from datetime import datetime, timedelta, timezone

    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        # Verify the email exists
        c.execute("SELECT email FROM users WHERE email = ?", (email,))
        row = c.fetchone()
        if not row:
            return None

        # Invalidate any previous unused tokens for this email
        c.execute(
            "UPDATE password_reset_tokens SET used = 1 WHERE email = ? AND used = 0",
            (email,)
        )

        token      = secrets.token_urlsafe(32)   # 43-character URL-safe string
        expires_at = (
            datetime.now(timezone.utc) + timedelta(hours=1)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        c.execute(
            "INSERT INTO password_reset_tokens (email, token, expires_at, used, created_at)"
            " VALUES (?, ?, ?, 0, ?)",
            (email, token, expires_at, created_at)
        )
        conn.commit()
        print(f"[DB] Password reset token created for {email} (expires {expires_at})")
        return token
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] create_reset_token: {type(e).__name__}: {e}")
        return None
    finally:
        conn.close()


def get_reset_token(token: str) -> dict | None:
    """
    Looks up a password reset token.
    Returns the token row dict if the token exists, has not been used, and has
    not expired.  Returns None for any invalid/expired/used token.
    """
    from datetime import datetime, timezone

    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        c.execute(
            "SELECT email, expires_at, used FROM password_reset_tokens WHERE token = ?",
            (token,)
        )
        row = c.fetchone()
        if not row:
            return None

        email, expires_at, used = row
        if used:
            return None

        # Check expiry
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        if now > expires_at:
            return None

        return {"email": email, "expires_at": expires_at}
    except Exception as e:
        print(f"[ERROR] get_reset_token: {type(e).__name__}: {e}")
        return None
    finally:
        conn.close()


def use_reset_token(token: str, new_password_hash: str) -> bool:
    """
    Atomically validates the token and updates the user's password.
    Marks the token as used so it cannot be replayed.
    Returns True on success, False if the token is invalid/expired/used.
    """
    init_db()
    conn = get_connection()
    c    = conn.cursor()
    try:
        token_data = get_reset_token(token)
        if not token_data:
            return False

        email = token_data["email"]

        # Update password
        c.execute(
            "UPDATE users SET password = ? WHERE email = ?",
            (new_password_hash, email)
        )
        # Mark token as used
        c.execute(
            "UPDATE password_reset_tokens SET used = 1 WHERE token = ?",
            (token,)
        )
        conn.commit()
        print(f"[DB] Password reset completed for {email}")
        return True
    except Exception as e:
        conn.rollback()
        print(f"[ERROR] use_reset_token: {type(e).__name__}: {e}")
        return False
    finally:
        conn.close()