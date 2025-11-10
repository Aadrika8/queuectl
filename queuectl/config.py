
from __future__ import annotations
from .db import connect, get_config, set_config, DEFAULT_DB_PATH
from pathlib import Path

def show_all(db_path: str | None = None):
    conn = connect(Path(db_path) if db_path else DEFAULT_DB_PATH)
    cur = conn.execute("SELECT key, value FROM config ORDER BY key")
    return {row["key"]: row["value"] for row in cur.fetchall()}

def set_value(key: str, value: str, db_path: str | None = None):
    conn = connect(Path(db_path) if db_path else DEFAULT_DB_PATH)
    set_config(conn, key, value)
