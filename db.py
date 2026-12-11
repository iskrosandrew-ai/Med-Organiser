"""Persistence layer for تيتا حبيبتنا (Supabase PostgreSQL with SQLite fallback)."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DB_PATH = (
    "/tmp/teta_meds.db"
    if os.getenv("VERCEL")
    else os.path.join(BASE_DIR, "data", "teta_meds.db")
)

_supabase_client: Any = None


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _local_now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def use_supabase() -> bool:
    """Return True when Supabase credentials are configured in the environment."""
    return bool(os.getenv("SUPABASE_URL", "").strip() and os.getenv("SUPABASE_KEY", "").strip())


def get_supabase():
    """Return a cached Supabase client instance."""
    global _supabase_client
    if _supabase_client is None:
        from supabase import create_client

        url = os.getenv("SUPABASE_URL", "").strip()
        key = os.getenv("SUPABASE_KEY", "").strip()
        _supabase_client = create_client(url, key)
    return _supabase_client


def reset_supabase_client() -> None:
    """Reset the cached Supabase client (useful for tests or credential updates)."""
    global _supabase_client
    _supabase_client = None


def get_db_path() -> str:
    """Return the configured SQLite database file path."""
    return os.getenv("DATABASE_PATH", DEFAULT_DB_PATH)


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection configured for safe concurrent access."""
    db_path = get_db_path()
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Initialize SQLite tables when running without Supabase."""
    if use_supabase():
        return
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS family_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                display_name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS medicines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                dosage_note TEXT NOT NULL DEFAULT '',
                schedule_type TEXT NOT NULL CHECK(schedule_type IN ('interval', 'specific')),
                times_per_day INTEGER NOT NULL DEFAULT 1,
                interval_hours REAL NOT NULL DEFAULT 24,
                start_time TEXT NOT NULL DEFAULT '08:00',
                times_json TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS dose_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                medicine_id INTEGER NOT NULL,
                dose_date TEXT NOT NULL,
                scheduled_time TEXT NOT NULL,
                given INTEGER NOT NULL DEFAULT 0,
                given_at TEXT NOT NULL DEFAULT '',
                given_by TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL,
                UNIQUE(medicine_id, dose_date, scheduled_time),
                FOREIGN KEY(medicine_id) REFERENCES medicines(id) ON DELETE CASCADE
            );
            """
        )


def normalize_time_str(raw: str) -> str:
    """Validate and normalize a time string into HH:MM 24-hour format."""
    cleaned = raw.strip()
    parts = cleaned.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time format: {raw}")
    hour = int(parts[0])
    minute = int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Time out of range: {raw}")
    return f"{hour:02d}:{minute:02d}"


def compute_interval_times(
    times_per_day: int,
    interval_hours: float,
    start_time: str,
) -> list[str]:
    """Compute sorted unique HH:MM times for an interval-based daily schedule."""
    if times_per_day < 1 or times_per_day > 24:
        raise ValueError("times_per_day must be between 1 and 24")
    if interval_hours <= 0 or interval_hours > 24:
        raise ValueError("interval_hours must be between 0 and 24")

    norm_start = normalize_time_str(start_time)
    start_h, start_m = map(int, norm_start.split(":"))
    start_total_minutes = start_h * 60 + start_m
    step_minutes = round(interval_hours * 60)

    times_set: set[str] = set()
    for idx in range(times_per_day):
        total_min = (start_total_minutes + idx * step_minutes) % (24 * 60)
        hh, mm = divmod(total_min, 60)
        times_set.add(f"{hh:02d}:{mm:02d}")

    return sorted(times_set)


def parse_specific_times(raw_times: str) -> list[str]:
    """Parse comma-separated or whitespace-separated HH:MM times."""
    tokens = [
        t.strip()
        for t in raw_times.replace("،", ",").replace("\n", ",").split(",")
        if t.strip()
    ]
    if not tokens:
        raise ValueError("At least one time is required")
    normalized = {normalize_time_str(tok) for tok in tokens}
    return sorted(normalized)


def record_family_account(display_name: str) -> None:
    """Record or update a family member's account entry on sign-in."""
    clean_name = display_name.strip()
    if not clean_name:
        return

    if use_supabase():
        sb = get_supabase()
        now = _utc_now_iso()
        sb.table("family_accounts").upsert(
            {"display_name": clean_name, "last_seen_at": now},
            on_conflict="display_name",
        ).execute()
        return

    now = _local_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO family_accounts (display_name, created_at, last_seen_at)
            VALUES (?, ?, ?)
            ON CONFLICT(display_name) DO UPDATE SET last_seen_at = excluded.last_seen_at
            """,
            (clean_name, now, now),
        )


def list_medicines(active_only: bool = True) -> list[dict]:
    """Return medicines ordered by name."""
    if use_supabase():
        sb = get_supabase()
        query = sb.table("medicines").select("*")
        if active_only:
            query = query.eq("is_active", True)
        res = query.order("name").execute()
        rows = res.data or []
        result = []
        for row in rows:
            item = dict(row)
            item["times"] = json.loads(item["times_json"])
            result.append(item)
        result.sort(key=lambda m: m["name"].lower())
        return result

    query = "SELECT * FROM medicines"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY name COLLATE NOCASE ASC"

    with get_conn() as conn:
        rows = conn.execute(query).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["times"] = json.loads(item["times_json"])
        result.append(item)
    return result


def get_medicine(med_id: int) -> dict | None:
    """Return a single medicine by ID, or None if not found."""
    if use_supabase():
        sb = get_supabase()
        res = sb.table("medicines").select("*").eq("id", med_id).limit(1).execute()
        rows = res.data or []
        if not rows:
            return None
        item = dict(rows[0])
        item["times"] = json.loads(item["times_json"])
        return item

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM medicines WHERE id = ?", (med_id,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["times"] = json.loads(item["times_json"])
    return item


def add_medicine(
    name: str,
    dosage_note: str,
    schedule_type: str,
    times_per_day: int,
    interval_hours: float,
    start_time: str,
    times: list[str],
) -> int:
    """Insert a new active medicine and return its ID."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Medicine name is required")
    sorted_times = sorted({normalize_time_str(t) for t in times})
    if not sorted_times:
        raise ValueError("At least one scheduled time is required")
    norm_start = normalize_time_str(start_time)

    if use_supabase():
        sb = get_supabase()
        now = _utc_now_iso()
        res = (
            sb.table("medicines")
            .insert(
                {
                    "name": clean_name,
                    "dosage_note": dosage_note.strip(),
                    "schedule_type": schedule_type,
                    "times_per_day": int(times_per_day),
                    "interval_hours": float(interval_hours),
                    "start_time": norm_start,
                    "times_json": json.dumps(sorted_times),
                    "is_active": True,
                    "created_at": now,
                    "updated_at": now,
                }
            )
            .execute()
        )
        return int(res.data[0]["id"])

    now = _local_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO medicines (
                name, dosage_note, schedule_type, times_per_day,
                interval_hours, start_time, times_json, is_active,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
            """,
            (
                clean_name,
                dosage_note.strip(),
                schedule_type,
                int(times_per_day),
                float(interval_hours),
                norm_start,
                json.dumps(sorted_times),
                now,
                now,
            ),
        )
        return int(cur.lastrowid)


def update_medicine(
    med_id: int,
    name: str,
    dosage_note: str,
    schedule_type: str,
    times_per_day: int,
    interval_hours: float,
    start_time: str,
    times: list[str],
) -> None:
    """Update an existing medicine's details and schedule."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Medicine name is required")
    sorted_times = sorted({normalize_time_str(t) for t in times})
    if not sorted_times:
        raise ValueError("At least one scheduled time is required")
    norm_start = normalize_time_str(start_time)

    if use_supabase():
        sb = get_supabase()
        now = _utc_now_iso()
        sb.table("medicines").update(
            {
                "name": clean_name,
                "dosage_note": dosage_note.strip(),
                "schedule_type": schedule_type,
                "times_per_day": int(times_per_day),
                "interval_hours": float(interval_hours),
                "start_time": norm_start,
                "times_json": json.dumps(sorted_times),
                "updated_at": now,
            }
        ).eq("id", med_id).execute()
        return

    now = _local_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE medicines
            SET name = ?, dosage_note = ?, schedule_type = ?,
                times_per_day = ?, interval_hours = ?, start_time = ?,
                times_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                clean_name,
                dosage_note.strip(),
                schedule_type,
                int(times_per_day),
                float(interval_hours),
                norm_start,
                json.dumps(sorted_times),
                now,
                med_id,
            ),
        )


def delete_medicine(med_id: int) -> None:
    """Deactivate a medicine so it no longer appears in schedules."""
    if use_supabase():
        sb = get_supabase()
        sb.table("medicines").update(
            {"is_active": False, "updated_at": _utc_now_iso()}
        ).eq("id", med_id).execute()
        return

    now = _local_now_iso()
    with get_conn() as conn:
        conn.execute(
            "UPDATE medicines SET is_active = 0, updated_at = ? WHERE id = ?",
            (now, med_id),
        )


def get_day_schedule(dose_date: str) -> list[dict]:
    """Return all scheduled doses for a date (YYYY-MM-DD), sorted by time."""
    medicines = list_medicines(active_only=True)

    if use_supabase():
        sb = get_supabase()
        res = sb.table("dose_logs").select("*").eq("dose_date", dose_date).execute()
        log_rows = res.data or []
    else:
        with get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM dose_logs WHERE dose_date = ?",
                (dose_date,),
            ).fetchall()
        log_rows = [dict(r) for r in rows]

    logs_map: dict[tuple[int, str], dict] = {
        (int(r["medicine_id"]), r["scheduled_time"]): r for r in log_rows
    }

    schedule: list[dict] = []
    for med in medicines:
        for sched_time in med["times"]:
            log = logs_map.get((med["id"], sched_time), {})
            schedule.append(
                {
                    "medicine_id": med["id"],
                    "medicine_name": med["name"],
                    "dosage_note": med["dosage_note"],
                    "dose_date": dose_date,
                    "scheduled_time": sched_time,
                    "given": bool(log.get("given", False)),
                    "given_at": log.get("given_at", ""),
                    "given_by": log.get("given_by", ""),
                    "note": log.get("note", ""),
                }
            )

    schedule.sort(key=lambda d: (d["scheduled_time"], d["medicine_name"].lower()))
    return schedule


def set_dose_given(
    medicine_id: int,
    dose_date: str,
    scheduled_time: str,
    given: bool,
    given_by: str = "",
) -> None:
    """Idempotently mark or unmark a specific dose as given without duplication."""
    given_at = datetime.now().strftime("%H:%M") if given else ""
    clean_by = given_by.strip() if given else ""

    if use_supabase():
        sb = get_supabase()
        now = _utc_now_iso()
        existing = (
            sb.table("dose_logs")
            .select("id")
            .eq("medicine_id", medicine_id)
            .eq("dose_date", dose_date)
            .eq("scheduled_time", scheduled_time)
            .limit(1)
            .execute()
        )
        if existing.data:
            sb.table("dose_logs").update(
                {
                    "given": bool(given),
                    "given_at": given_at,
                    "given_by": clean_by if given else "",
                    "updated_at": now,
                }
            ).eq("id", existing.data[0]["id"]).execute()
        else:
            try:
                sb.table("dose_logs").insert(
                    {
                        "medicine_id": medicine_id,
                        "dose_date": dose_date,
                        "scheduled_time": scheduled_time,
                        "given": bool(given),
                        "given_at": given_at,
                        "given_by": clean_by,
                        "note": "",
                        "updated_at": now,
                    }
                ).execute()
            except Exception:
                # Concurrent insert hit the unique constraint; update the existing row
                sb.table("dose_logs").update(
                    {
                        "given": bool(given),
                        "given_at": given_at,
                        "given_by": clean_by if given else "",
                        "updated_at": now,
                    }
                ).eq("medicine_id", medicine_id).eq("dose_date", dose_date).eq(
                    "scheduled_time", scheduled_time
                ).execute()
        return

    now = _local_now_iso()
    given_int = 1 if given else 0
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO dose_logs (
                medicine_id, dose_date, scheduled_time, given, given_at, given_by, note, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, '', ?)
            ON CONFLICT(medicine_id, dose_date, scheduled_time) DO UPDATE SET
                given = excluded.given,
                given_at = excluded.given_at,
                given_by = CASE
                    WHEN excluded.given = 1 THEN excluded.given_by
                    ELSE ''
                END,
                updated_at = excluded.updated_at
            """,
            (medicine_id, dose_date, scheduled_time, given_int, given_at, clean_by, now),
        )


def save_dose_note(
    medicine_id: int,
    dose_date: str,
    scheduled_time: str,
    note: str,
) -> None:
    """Create or update the note for a specific scheduled dose."""
    clean_note = note.strip()

    if use_supabase():
        sb = get_supabase()
        now = _utc_now_iso()
        existing = (
            sb.table("dose_logs")
            .select("id")
            .eq("medicine_id", medicine_id)
            .eq("dose_date", dose_date)
            .eq("scheduled_time", scheduled_time)
            .limit(1)
            .execute()
        )
        if existing.data:
            sb.table("dose_logs").update(
                {"note": clean_note, "updated_at": now}
            ).eq("id", existing.data[0]["id"]).execute()
        else:
            try:
                sb.table("dose_logs").insert(
                    {
                        "medicine_id": medicine_id,
                        "dose_date": dose_date,
                        "scheduled_time": scheduled_time,
                        "given": False,
                        "given_at": "",
                        "given_by": "",
                        "note": clean_note,
                        "updated_at": now,
                    }
                ).execute()
            except Exception:
                sb.table("dose_logs").update(
                    {"note": clean_note, "updated_at": now}
                ).eq("medicine_id", medicine_id).eq("dose_date", dose_date).eq(
                    "scheduled_time", scheduled_time
                ).execute()
        return

    now = _local_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO dose_logs (
                medicine_id, dose_date, scheduled_time, given, given_at, given_by, note, updated_at
            ) VALUES (?, ?, ?, 0, '', '', ?, ?)
            ON CONFLICT(medicine_id, dose_date, scheduled_time) DO UPDATE SET
                note = excluded.note,
                updated_at = excluded.updated_at
            """,
            (medicine_id, dose_date, scheduled_time, clean_note, now),
        )
