"""Append-only double-entry ledger service backed by the unified `ledger` table."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.audit import append_audit
from core.db import bump_db_version


class LedgerError(ValueError):
    """Raised when a ledger invariant or period lock is violated."""


def _ensure_period_open(conn: sqlite3.Connection, entry_date: str) -> None:
    month = entry_date[:7]
    row = conn.execute("SELECT status FROM periods WHERE month = ?", (month,)).fetchone()
    if row is None:
        conn.execute("INSERT INTO periods (month, status) VALUES (?, 'OPEN')", (month,))
    elif row["status"] == "CLOSED":
        raise LedgerError(f"Period {month} is CLOSED; cannot post or reverse entries in a closed period.")


def _next_entry_id(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COALESCE(MAX(entry_id), 0) + 1 AS nxt FROM ledger").fetchone()
    return int(row["nxt"])


def post_entry(
    conn: sqlite3.Connection,
    entry_date: str,
    narration: str,
    lines: List[Dict[str, Any]],
    source: str,
    source_ref: Optional[str] = None,
    confidence: Optional[float] = None,
    ai_reasoning: Optional[str] = None,
    created_by: str = "SYSTEM",
    reverses_entry_id: Optional[int] = None,
    rule_results_json: Optional[str] = None,
    commit: bool = True,
) -> int:
    """Validate and atomically insert balanced transaction lines into the unified `ledger` table."""
    if not lines or len(lines) < 2:
        raise LedgerError("Journal entry must have at least 2 lines.")

    _ensure_period_open(conn, entry_date)

    total_debit = 0
    total_credit = 0
    for idx, line in enumerate(lines):
        code = str(line["account_code"])
        d = int(line.get("debit_paise", 0))
        c = int(line.get("credit_paise", 0))
        if d < 0 or c < 0:
            raise LedgerError(f"Line {idx}: negative amounts are not allowed.")
        if (d > 0 and c > 0) or (d == 0 and c == 0):
            raise LedgerError(f"Line {idx}: exactly one of debit_paise or credit_paise must be > 0.")
        acct = conn.execute("SELECT active FROM accounts WHERE code = ?", (code,)).fetchone()
        if acct is None or acct["active"] != 1:
            raise LedgerError(f"Line {idx}: account_code {code!r} does not exist or is inactive.")
        total_debit += d
        total_credit += c

    if total_debit != total_credit or total_debit <= 0:
        raise LedgerError(
            f"Unbalanced entry: total debits ({total_debit}) != total credits ({total_credit})."
        )

    entry_id = _next_entry_id(conn)
    now_iso = datetime.now(timezone.utc).isoformat()

    for line in lines:
        conn.execute(
            """
            INSERT INTO ledger (
                entry_id, entry_date, narration, account_code, debit_paise, credit_paise,
                source, source_ref, status, confidence, ai_reasoning, reverses_entry_id,
                created_by, created_at, rule_results_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'DRAFT', ?, ?, ?, ?, ?, ?)
            """,
            (
                entry_id,
                entry_date,
                narration,
                str(line["account_code"]),
                int(line.get("debit_paise", 0)),
                int(line.get("credit_paise", 0)),
                source,
                source_ref,
                confidence,
                ai_reasoning,
                reverses_entry_id,
                created_by,
                now_iso,
                rule_results_json,
            ),
        )

    # Fires trg_ledger_balance_on_post at database level
    conn.execute("UPDATE ledger SET status = 'POSTED' WHERE entry_id = ?", (entry_id,))

    append_audit(
        conn,
        actor=created_by,
        action="POST_ENTRY",
        entity="ledger",
        entity_id=entry_id,
        payload={
            "entry_date": entry_date,
            "narration": narration,
            "source": source,
            "source_ref": source_ref,
            "total_paise": total_debit,
            "reverses_entry_id": reverses_entry_id,
            "lines": [
                {
                    "account_code": str(l["account_code"]),
                    "debit_paise": int(l.get("debit_paise", 0)),
                    "credit_paise": int(l.get("credit_paise", 0)),
                }
                for l in lines
            ],
        },
        ts=now_iso,
    )
    bump_db_version(conn)
    if commit:
        conn.commit()
    return entry_id


def reverse_entry(
    conn: sqlite3.Connection,
    entry_id: int,
    reason: str,
    actor: str = "USER",
    reverse_date: Optional[str] = None,
    commit: bool = True,
) -> int:
    """Create an opposite reversal entry linked to the original and mark original REVERSED."""
    orig_lines = conn.execute(
        "SELECT * FROM ledger WHERE entry_id = ? ORDER BY id ASC", (entry_id,)
    ).fetchall()
    if not orig_lines:
        raise LedgerError(f"Entry #{entry_id} not found.")
    orig_status = orig_lines[0]["status"]
    if orig_status == "REVERSED":
        raise LedgerError(f"Entry #{entry_id} is already REVERSED.")
    if orig_status != "POSTED":
        raise LedgerError(f"Entry #{entry_id} has status {orig_status}, cannot reverse.")

    target_date = reverse_date or orig_lines[0]["entry_date"]
    _ensure_period_open(conn, target_date)

    rev_lines = [
        {
            "account_code": l["account_code"],
            "debit_paise": l["credit_paise"],
            "credit_paise": l["debit_paise"],
        }
        for l in orig_lines
    ]

    rev_id = post_entry(
        conn,
        entry_date=target_date,
        narration=f"REVERSAL of #{entry_id}: {reason}",
        lines=rev_lines,
        source="REVERSAL",
        source_ref=f"REV-{entry_id}",
        created_by=actor,
        reverses_entry_id=entry_id,
        commit=False,
    )

    conn.execute("UPDATE ledger SET status = 'REVERSED' WHERE entry_id = ?", (entry_id,))
    append_audit(
        conn,
        actor=actor,
        action="REVERSE_ENTRY",
        entity="ledger",
        entity_id=entry_id,
        payload={"reversal_entry_id": rev_id, "reason": reason},
    )
    bump_db_version(conn)
    if commit:
        conn.commit()
    return rev_id


def trial_balance(conn: sqlite3.Connection, as_of: Optional[str] = None) -> List[Dict[str, Any]]:
    """Compute trial balance across all active accounts up to as_of (inclusive)."""
    date_filter = "AND l.entry_date <= ?" if as_of else ""
    params: tuple[Any, ...] = (as_of,) if as_of else ()

    rows = conn.execute(
        f"""
        SELECT
            a.code,
            a.name,
            a.type,
            a.normal_side,
            COALESCE(SUM(l.debit_paise), 0) AS total_debit_paise,
            COALESCE(SUM(l.credit_paise), 0) AS total_credit_paise
        FROM accounts a
        LEFT JOIN ledger l ON a.code = l.account_code
            AND l.status IN ('POSTED', 'REVERSED')
            {date_filter}
        GROUP BY a.code, a.name, a.type, a.normal_side
        ORDER BY a.code ASC
        """,
        params,
    ).fetchall()

    result: List[Dict[str, Any]] = []
    for r in rows:
        td = int(r["total_debit_paise"])
        tc = int(r["total_credit_paise"])
        net = (td - tc) if r["normal_side"] == "DEBIT" else (tc - td)
        result.append(
            {
                "code": r["code"],
                "name": r["name"],
                "type": r["type"],
                "normal_side": r["normal_side"],
                "total_debit_paise": td,
                "total_credit_paise": tc,
                "net_balance_paise": net,
            }
        )
    return result


def account_ledger(
    conn: sqlite3.Connection,
    account_code: str,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return chronological ledger lines for an account with running balance."""
    acct = conn.execute(
        "SELECT code, name, normal_side FROM accounts WHERE code = ?", (account_code,)
    ).fetchone()
    if acct is None:
        raise LedgerError(f"Unknown account code: {account_code}")

    clauses = ["account_code = ?", "status IN ('POSTED', 'REVERSED')"]
    params: List[Any] = [account_code]
    if date_from:
        clauses.append("entry_date >= ?")
        params.append(date_from)
    if date_to:
        clauses.append("entry_date <= ?")
        params.append(date_to)

    where_sql = " AND ".join(clauses)
    rows = conn.execute(
        f"""
        SELECT entry_id, entry_date, narration, source, status, debit_paise, credit_paise
        FROM ledger
        WHERE {where_sql}
        ORDER BY entry_date ASC, entry_id ASC, id ASC
        """,
        tuple(params),
    ).fetchall()

    running = 0
    out: List[Dict[str, Any]] = []
    for r in rows:
        d = int(r["debit_paise"])
        c = int(r["credit_paise"])
        running += (d - c) if acct["normal_side"] == "DEBIT" else (c - d)
        out.append(
            {
                "entry_id": r["entry_id"],
                "entry_date": r["entry_date"],
                "narration": r["narration"],
                "source": r["source"],
                "status": r["status"],
                "debit_paise": d,
                "credit_paise": c,
                "running_balance_paise": running,
            }
        )
    return out
