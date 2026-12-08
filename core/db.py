"""SQLite database connection, initialization, and settings helpers."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

from core.coa import CHART_OF_ACCOUNTS

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def get_db_path(db_path: Optional[str | Path] = None) -> Path:
    """Resolve database path from argument or DB_PATH env var."""
    if db_path is not None:
        p = Path(db_path)
    else:
        env_path = os.getenv("DB_PATH", "data/receiptbooks.db")
        p = Path(env_path)
        if not p.is_absolute():
            p = ROOT_DIR / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def get_connection(
    db_path: Optional[str | Path] = None,
    read_only: bool = False,
) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory and foreign keys enabled."""
    path = get_db_path(db_path)
    if read_only:
        uri = f"file:{path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    else:
        conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    if not read_only:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(db_path: Optional[str | Path] = None) -> Path:
    """Initialize schema, chart of accounts, periods, and default settings."""
    path = get_db_path(db_path)
    conn = get_connection(path)
    try:
        schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
        conn.executescript(schema_sql)

        # Seed Chart of Accounts
        for acct in CHART_OF_ACCOUNTS:
            conn.execute(
                """
                INSERT OR IGNORE INTO accounts (code, name, type, normal_side, cash_flow_class, active)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (acct.code, acct.name, acct.type, acct.normal_side, acct.cash_flow_class),
            )

        # Seed fiscal periods 2025-12 through 2026-11
        months = ["2025-12"] + [f"2026-{m:02d}" for m in range(1, 12)]
        for month in months:
            conn.execute(
                "INSERT OR IGNORE INTO periods (month, status) VALUES (?, 'OPEN')",
                (month,),
            )

        # Default settings
        defaults = {
            "BUSINESS_NAME": "Brew & Bites Café, Chennai",
            "LLM_PROVIDER": os.getenv("LLM_PROVIDER", "mock"),
            "LLM_MODEL": os.getenv("LLM_MODEL", ""),
            "CONFIDENCE_THRESHOLD": os.getenv("CONFIDENCE_THRESHOLD", "0.80"),
            "MOCK_LLM_ERROR_RATE": os.getenv("MOCK_LLM_ERROR_RATE", "0.0"),
            "MIN_CASH_PAISE": os.getenv("MIN_CASH_PAISE", "5000000"),
            "GST_SALES_RATE": "0.05",
            "GST_RAW_RATE": "0.05",
            "GST_STD_RATE": "0.18",
            "DB_VERSION": "1",
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (k, str(v)),
            )

        conn.commit()
    finally:
        conn.close()
    return path


def get_setting(conn: sqlite3.Connection, key: str, default: Optional[str] = None) -> Optional[str]:
    """Fetch a setting value from the settings table."""
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(conn: sqlite3.Connection, key: str, value: Any) -> None:
    """Upsert a setting value."""
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, str(value)),
    )


def bump_db_version(conn: sqlite3.Connection) -> int:
    """Increment DB_VERSION counter for cache invalidation."""
    cur = int(get_setting(conn, "DB_VERSION", "1") or "1")
    nxt = cur + 1
    set_setting(conn, "DB_VERSION", str(nxt))
    return nxt


def get_db_version(db_path: Optional[str | Path] = None) -> int:
    """Return current DB_VERSION (safe if DB does not exist yet)."""
    path = get_db_path(db_path)
    if not path.exists():
        return 0
    conn = get_connection(path, read_only=True)
    try:
        val = get_setting(conn, "DB_VERSION", "1")
        return int(val or "1")
    except sqlite3.Error:
        return 0
    finally:
        conn.close()
