"""Sync the local SQLite database (data/receiptbooks.db) into PostgreSQL for pgAdmin viewing."""

from __future__ import annotations

import argparse
import os
import sqlite3
from pathlib import Path
from typing import Optional

import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from psycopg2.extras import execute_values

from core.db import get_connection, get_db_path

PG_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS accounts (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    normal_side TEXT NOT NULL,
    cash_flow_class TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS periods (
    id INTEGER PRIMARY KEY,
    month TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY,
    entry_id INTEGER NOT NULL,
    entry_date TEXT NOT NULL,
    narration TEXT NOT NULL,
    account_code TEXT NOT NULL REFERENCES accounts(code),
    debit_paise BIGINT NOT NULL DEFAULT 0,
    credit_paise BIGINT NOT NULL DEFAULT 0,
    source TEXT NOT NULL,
    source_ref TEXT,
    status TEXT NOT NULL,
    confidence DOUBLE PRECISION,
    ai_reasoning TEXT,
    reverses_entry_id INTEGER,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    rule_results_json TEXT
);

CREATE TABLE IF NOT EXISTS bank_statement_lines (
    id INTEGER PRIMARY KEY,
    txn_date TEXT NOT NULL,
    narration TEXT NOT NULL,
    debit_paise BIGINT NOT NULL DEFAULT 0,
    credit_paise BIGINT NOT NULL DEFAULT 0,
    balance_paise BIGINT NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    matched_entry_id INTEGER,
    match_score DOUBLE PRECISION,
    import_hash TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS approval_queue (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,
    source_ref TEXT,
    proposal_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    status TEXT NOT NULL,
    reviewer_note TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY,
    month TEXT NOT NULL,
    account_code TEXT NOT NULL REFERENCES accounts(code),
    amount_paise BIGINT NOT NULL,
    UNIQUE(month, account_code)
);

CREATE TABLE IF NOT EXISTS corrections (
    id INTEGER PRIMARY KEY,
    pattern TEXT NOT NULL,
    account_code TEXT NOT NULL REFERENCES accounts(code),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ground_truth (
    id INTEGER PRIMARY KEY,
    txn_ref TEXT NOT NULL UNIQUE,
    expected_debit_account TEXT NOT NULL,
    expected_credit_account TEXT NOT NULL,
    expected_amount_paise BIGINT NOT NULL,
    anomaly_type TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_runs (
    id INTEGER PRIMARY KEY,
    run_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    error_rate DOUBLE PRECISION NOT NULL,
    results_json TEXT NOT NULL
);

CREATE OR REPLACE VIEW v_ledger AS
SELECT
    l.entry_id, l.entry_date, l.narration, l.account_code,
    a.name AS account_name, a.type AS account_type,
    l.debit_paise, l.credit_paise, l.source, l.status AS entry_status
FROM ledger l
JOIN accounts a ON l.account_code = a.code
WHERE l.status IN ('POSTED', 'REVERSED');

CREATE OR REPLACE VIEW v_monthly_pnl AS
SELECT
    substr(l.entry_date, 1, 7) AS month,
    a.code AS account_code, a.name AS account_name, a.type AS account_type,
    SUM(l.credit_paise - l.debit_paise) AS net_credit_paise,
    SUM(l.debit_paise - l.credit_paise) AS net_debit_paise
FROM ledger l
JOIN accounts a ON l.account_code = a.code
WHERE l.status IN ('POSTED', 'REVERSED') AND a.type IN ('Income', 'Expense')
GROUP BY substr(l.entry_date, 1, 7), a.code, a.name, a.type;
"""

TABLES_IN_ORDER = [
    "accounts",
    "periods",
    "ledger",
    "bank_statement_lines",
    "approval_queue",
    "budgets",
    "corrections",
    "audit_log",
    "ground_truth",
    "settings",
    "eval_runs",
]


def sync_sqlite_to_postgres(
    host: str = "localhost",
    port: int = 5432,
    dbname: str = "receiptbooks",
    user: str = "postgres",
    password: str = "",
    sqlite_path: Optional[Path] = None,
) -> dict[str, int]:
    """Create PostgreSQL database/schema and mirror all rows from SQLite."""
    # 1. Ensure target database exists
    admin_conn = psycopg2.connect(host=host, port=port, dbname="postgres", user=user, password=password)
    admin_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    with admin_conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (dbname,))
        if cur.fetchone() is None:
            cur.execute(f'CREATE DATABASE "{dbname}"')
    admin_conn.close()

    # 2. Create tables & truncate for clean mirror
    pg_conn = psycopg2.connect(host=host, port=port, dbname=dbname, user=user, password=password)
    s_conn = get_connection(get_db_path(sqlite_path), read_only=True)
    counts: dict[str, int] = {}
    try:
        with pg_conn.cursor() as cur:
            cur.execute(PG_SCHEMA_SQL)
            cur.execute(
                "TRUNCATE TABLE eval_runs, settings, ground_truth, audit_log, corrections, "
                "budgets, approval_queue, bank_statement_lines, ledger, periods, accounts RESTART IDENTITY CASCADE"
            )

            for table in TABLES_IN_ORDER:
                rows = s_conn.execute(f"SELECT * FROM {table}").fetchall()
                if not rows:
                    counts[table] = 0
                    continue
                cols = list(rows[0].keys())
                col_list = ", ".join(cols)
                values = [tuple(r[c] for c in cols) for r in rows]
                execute_values(cur, f"INSERT INTO {table} ({col_list}) VALUES %s", values)
                counts[table] = len(values)

        pg_conn.commit()
        return counts
    finally:
        s_conn.close()
        pg_conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sync SQLite DB to PostgreSQL for pgAdmin")
    parser.add_argument("--host", default=os.getenv("PG_HOST", "localhost"))
    parser.add_argument("--port", type=int, default=int(os.getenv("PG_PORT", "5432")))
    parser.add_argument("--db", default=os.getenv("PG_DB", "receiptbooks"))
    parser.add_argument("--user", default=os.getenv("PG_USER", "postgres"))
    parser.add_argument("--password", default=os.getenv("PG_PASSWORD", ""))
    args = parser.parse_args()

    res = sync_sqlite_to_postgres(
        host=args.host,
        port=args.port,
        dbname=args.db,
        user=args.user,
        password=args.password,
    )
    print("Synced tables to PostgreSQL:", res)
