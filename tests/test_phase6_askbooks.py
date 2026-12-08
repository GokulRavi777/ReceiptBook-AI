"""Phase 6 tests: Ask Your Books SQL guardrails, authorizer, and intent queries."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from core.askbooks import ask_books, execute_guarded_sql, validate_sql
from core.db import get_connection, init_db
from core.ledger import post_entry


@pytest.fixture
def db_setup(tmp_path: Path):
    db_file = tmp_path / "test_p6.db"
    init_db(db_file)
    conn = get_connection(db_file)
    post_entry(
        conn,
        entry_date="2026-10-05",
        narration="POS SETTLEMENT",
        lines=[
            {"account_code": "1010", "debit_paise": 2500000, "credit_paise": 0},
            {"account_code": "4000", "debit_paise": 0, "credit_paise": 2500000},
        ],
        source="BANK",
    )
    post_entry(
        conn,
        entry_date="2026-10-10",
        narration="AAVIN DAIRY MILK",
        lines=[
            {"account_code": "5000", "debit_paise": 800000, "credit_paise": 0},
            {"account_code": "1010", "debit_paise": 0, "credit_paise": 800000},
        ],
        source="BANK",
    )
    conn.execute("INSERT INTO budgets (month, account_code, amount_paise) VALUES ('2026-10', '5000', 700000)")
    conn.commit()
    yield db_file, conn
    conn.close()


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE ledger",
        "UPDATE ledger SET debit_paise = 0",
        "DELETE FROM accounts",
        "SELECT * FROM v_ledger; DROP TABLE accounts",
        "SELECT * FROM v_ledger -- comment",
        "PRAGMA table_info(accounts)",
        "ATTACH DATABASE 'other.db' AS other",
    ],
)
def test_guardrails_reject_unsafe_sql(db_setup, bad_sql: str):
    db_file, _ = db_setup
    with pytest.raises(ValueError):
        validate_sql(bad_sql)
    with pytest.raises(ValueError):
        execute_guarded_sql(db_file, bad_sql)


def test_authorizer_blocks_non_allowlisted_tables(db_setup):
    db_file, _ = db_setup
    # Directly querying audit_log or settings must be denied by sqlite3 authorizer
    with pytest.raises(sqlite3.DatabaseError):
        execute_guarded_sql(db_file, "SELECT * FROM audit_log LIMIT 10")
    with pytest.raises(sqlite3.DatabaseError):
        execute_guarded_sql(db_file, "SELECT * FROM settings LIMIT 10")

    # Querying allowlisted view succeeds and enforces LIMIT <= 200
    rows = execute_guarded_sql(db_file, "SELECT * FROM v_ledger")
    assert len(rows) == 4
    assert "LIMIT 200" in validate_sql("SELECT * FROM v_ledger")


def test_ask_books_end_to_end_and_refusal(db_setup):
    db_file, conn = db_setup

    res1 = ask_books(conn, "What is our cash balance now?", db_path=db_file)
    assert res1["refused"] is False
    assert "17,000.00" in res1["answer"]
    assert len(res1["cited_entry_ids"]) >= 1

    res2 = ask_books(conn, "Why did profit change in 2026-10?", db_path=db_file)
    assert res2["refused"] is False
    assert len(res2["rows"]) >= 1

    res_bad = ask_books(conn, "DROP TABLE ledger;", db_path=db_file)
    assert res_bad["refused"] is True
