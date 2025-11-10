from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import Any, Dict, Optional
import time
import os

DEFAULT_DB_PATH = Path(os.environ.get("QUEUECTL_DB", os.path.expanduser("~/.queuectl/queue.sqlite")))

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    command TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending','processing','completed','failed','dead')),
    attempts INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 3,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    run_at REAL NOT NULL DEFAULT (strftime('%s','now')),
    priority INTEGER NOT NULL DEFAULT 0,
    output TEXT,
    picked_by TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_state_runat ON jobs(state, run_at);
CREATE INDEX IF NOT EXISTS idx_jobs_priority ON jobs(priority DESC, created_at ASC);

CREATE TABLE IF NOT EXISTS config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workers (
    pid INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    last_heartbeat REAL NOT NULL,
    note TEXT
);
"""

DEFAULTS = {
    "max_retries": "3",
    "backoff_base": "2",
    "poll_interval": "0.5",
    "job_timeout": "0"
}

def open_connection(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    with conn:
        for stmt in SCHEMA.strip().split(";\n"):
            if stmt.strip():
                conn.execute(stmt)
        for key, val in DEFAULTS.items():
            conn.execute("INSERT OR IGNORE INTO config(key,value) VALUES(?,?)", (key, val))
    return conn

def current_ts() -> float:
    return time.time()

def get_config_value(conn: sqlite3.Connection, key: str, fallback: Optional[str] = None) -> str:
    cur = conn.execute("SELECT value FROM config WHERE key=?", (key,))
    row = cur.fetchone()
    return row["value"] if row else (fallback if fallback is not None else "")

def update_config_value(conn: sqlite3.Connection, key: str, value: str) -> None:
    with conn:
        conn.execute(
            "INSERT INTO config(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value)
        )

def store_task(conn: sqlite3.Connection, task: Dict[str, Any]) -> None:
    with conn:
        conn.execute(
            """INSERT INTO jobs(id, command, state, attempts, max_retries, created_at, updated_at, run_at, priority, output)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                task["id"],
                task["command"],
                task.get("state", "pending"),
                int(task.get("attempts", 0)),
                int(task.get("max_retries", int(get_config_value(conn, "max_retries", "3")))),
                task["created_at"],
                task["updated_at"],
                float(task.get("run_at", current_ts())),
                int(task.get("priority", 0)),
                task.get("output")
            )
        )

def fetch_tasks(conn: sqlite3.Connection, state: Optional[str] = None):
    if state:
        cur = conn.execute("SELECT * FROM jobs WHERE state=? ORDER BY priority DESC, created_at ASC", (state,))
    else:
        cur = conn.execute("SELECT * FROM jobs ORDER BY created_at DESC")
    return [dict(r) for r in cur.fetchall()]

def task_counts(conn: sqlite3.Connection):
    cur = conn.execute("SELECT state, COUNT(*) as count FROM jobs GROUP BY state")
    data = {r["state"]: r["count"] for r in cur.fetchall()}
    for s in ["pending", "processing", "completed", "failed", "dead"]:
        data.setdefault(s, 0)
    return data

def pick_next_task(conn: sqlite3.Connection, worker_id: str):
    with conn:
        row = conn.execute(
            """
            UPDATE jobs SET state='processing', updated_at=datetime('now'), picked_by=?
            WHERE id IN (
                SELECT id FROM jobs
                WHERE state='pending' AND run_at <= ?
                ORDER BY priority DESC, created_at ASC
                LIMIT 1
            )
            RETURNING *
            """,
            (worker_id, current_ts())
        ).fetchone()
        if row:
            return dict(row)
    return None

def ping_worker(conn: sqlite3.Connection, pid: int, note: str = ""):
    with conn:
        conn.execute(
            "INSERT INTO workers(pid, started_at, last_heartbeat, note) VALUES(?, datetime('now'), ?, ?) "
            "ON CONFLICT(pid) DO UPDATE SET last_heartbeat=excluded.last_heartbeat, note=excluded.note",
            (pid, current_ts(), note)
        )

def fetch_workers(conn: sqlite3.Connection):
    cur = conn.execute("SELECT * FROM workers ORDER BY last_heartbeat DESC")
    return [dict(r) for r in cur.fetchall()]

def remove_worker_entry(conn: sqlite3.Connection, pid: int):
    with conn:
        conn.execute("DELETE FROM workers WHERE pid=?", (pid,))

def mark_task_done(conn: sqlite3.Connection, task_id: str, output: str = ""):
    with conn:
        conn.execute("UPDATE jobs SET state='completed', updated_at=datetime('now'), output=? WHERE id=?", (output, task_id))

def handle_task_failure(conn: sqlite3.Connection, task_id: str, attempts: int, max_retries: int, base: int, error_output: str):
    attempts += 1
    if attempts > max_retries:
        with conn:
            conn.execute(
                "UPDATE jobs SET state='dead', attempts=?, updated_at=datetime('now'), output=? WHERE id=?",
                (attempts, error_output, task_id)
            )
        return "dead", attempts
    delay = base ** attempts
    run_at = current_ts() + delay
    with conn:
        conn.execute(
            "UPDATE jobs SET state='pending', attempts=?, updated_at=datetime('now'), run_at=?, output=? WHERE id=?",
            (attempts, run_at, error_output, task_id)
        )
    return "pending", attempts

def reset_from_dead(conn: sqlite3.Connection, task_id: str):
    with conn:
        conn.execute(
            "UPDATE jobs SET state='pending', attempts=0, updated_at=datetime('now'), run_at=strftime('%s','now') WHERE id=? AND state='dead'",
            (task_id,)
        )

def fetch_status(conn: sqlite3.Connection):
    return {
        "counts": task_counts(conn),
        "workers": fetch_workers(conn)
    }
