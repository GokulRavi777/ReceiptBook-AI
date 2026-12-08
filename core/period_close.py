"""Period close checklist, depreciation adjustment, GST summary, lock/reopen."""

from __future__ import annotations

import calendar
import sqlite3
from typing import Any, Dict, Optional

from core.audit import append_audit
from core.db import bump_db_version
from core.ledger import post_entry, trial_balance

MONTHLY_DEPRECIATION_PAISE = 333_333  # ₹3,333.33/month (10% p.a. on ₹4,00,000)


def _month_end_date(month: str) -> str:
    yr, mo = map(int, month.split("-"))
    last_day = calendar.monthrange(yr, mo)[1]
    return f"{yr:04d}-{mo:02d}-{last_day:02d}"


def post_monthly_depreciation(conn: sqlite3.Connection, month: str, actor: str = "USER") -> int:
    """Post monthly depreciation adjusting entry (Dr 5800, Cr 1590) if not already posted."""
    existing = conn.execute(
        """
        SELECT entry_id FROM ledger
        WHERE source = 'ADJUSTMENT'
          AND status = 'POSTED'
          AND substr(entry_date, 1, 7) = ?
          AND source_ref = ?
        LIMIT 1
        """,
        (month, f"DEP-{month}"),
    ).fetchone()
    if existing:
        return int(existing["entry_id"])

    end_dt = _month_end_date(month)
    return post_entry(
        conn,
        entry_date=end_dt,
        narration=f"Monthly depreciation on Equipment (10% p.a. straight line) - {month}",
        lines=[
            {"account_code": "5800", "debit_paise": MONTHLY_DEPRECIATION_PAISE, "credit_paise": 0},
            {"account_code": "1590", "debit_paise": 0, "credit_paise": MONTHLY_DEPRECIATION_PAISE},
        ],
        source="ADJUSTMENT",
        source_ref=f"DEP-{month}",
        created_by=actor,
    )


def get_close_checklist(conn: sqlite3.Connection, month: str) -> Dict[str, Any]:
    """Evaluate all 5 period close checklist items for a YYYY-MM month."""
    p_row = conn.execute("SELECT status FROM periods WHERE month = ?", (month,)).fetchone()
    period_status = p_row["status"] if p_row else "OPEN"

    # 1. All bank lines for month matched or ignored
    unmatched_bank = conn.execute(
        """
        SELECT COUNT(*) AS cnt FROM bank_statement_lines
        WHERE substr(txn_date, 1, 7) = ?
          AND status NOT IN ('MATCHED', 'IGNORED')
        """,
        (month,),
    ).fetchone()["cnt"]

    # 2. Approval queue empty for the month
    pending_rows = conn.execute(
        "SELECT proposal_json FROM approval_queue WHERE status = 'PENDING'"
    ).fetchall()
    pending_month = sum(1 for r in pending_rows if f'"date":"{month}' in r["proposal_json"] or f'"date": "{month}' in r["proposal_json"])

    # 3. Monthly depreciation adjusting entry posted
    dep_row = conn.execute(
        """
        SELECT entry_id FROM ledger
        WHERE source = 'ADJUSTMENT'
          AND status = 'POSTED'
          AND substr(entry_date, 1, 7) = ?
          AND source_ref = ?
        LIMIT 1
        """,
        (month, f"DEP-{month}"),
    ).fetchone()
    dep_posted = dep_row is not None

    # 4. GST payable summary (output 2100 minus input 1100 for the month)
    gst_out = conn.execute(
        """
        SELECT COALESCE(SUM(credit_paise - debit_paise), 0) AS net
        FROM ledger
        WHERE account_code = '2100' AND status IN ('POSTED', 'REVERSED')
          AND substr(entry_date, 1, 7) = ?
        """,
        (month,),
    ).fetchone()["net"]
    gst_in = conn.execute(
        """
        SELECT COALESCE(SUM(debit_paise - credit_paise), 0) AS net
        FROM ledger
        WHERE account_code = '1100' AND status IN ('POSTED', 'REVERSED')
          AND substr(entry_date, 1, 7) = ?
        """,
        (month,),
    ).fetchone()["net"]

    # 5. Trial balance balanced as of month end
    tb = trial_balance(conn, as_of=_month_end_date(month))
    tot_d = sum(r["total_debit_paise"] for r in tb)
    tot_c = sum(r["total_credit_paise"] for r in tb)
    tb_balanced = tot_d == tot_c

    can_lock = (unmatched_bank == 0) and (pending_month == 0) and dep_posted and tb_balanced

    return {
        "month": month,
        "status": period_status,
        "unmatched_bank_count": int(unmatched_bank),
        "bank_lines_ok": unmatched_bank == 0,
        "pending_approvals_count": int(pending_month),
        "approval_queue_ok": pending_month == 0,
        "depreciation_posted": dep_posted,
        "gst_output_paise": int(gst_out),
        "gst_input_paise": int(gst_in),
        "gst_net_payable_paise": int(gst_out) - int(gst_in),
        "trial_balance_ok": tb_balanced,
        "can_lock": can_lock,
    }


def lock_period(conn: sqlite3.Connection, month: str, actor: str = "USER") -> None:
    """Lock a period (status = CLOSED) after verifying checklist passes."""
    chk = get_close_checklist(conn, month)
    if not chk["can_lock"]:
        raise ValueError(
            f"Cannot lock period {month}: "
            f"unmatched_bank={chk['unmatched_bank_count']}, "
            f"pending_approvals={chk['pending_approvals_count']}, "
            f"depreciation_posted={chk['depreciation_posted']}, "
            f"tb_ok={chk['trial_balance_ok']}"
        )
    conn.execute(
        "INSERT INTO periods (month, status) VALUES (?, 'CLOSED') "
        "ON CONFLICT(month) DO UPDATE SET status = 'CLOSED'",
        (month,),
    )
    append_audit(conn, actor, "PERIOD_LOCK", "periods", month, chk)
    bump_db_version(conn)
    conn.commit()


def reopen_period(conn: sqlite3.Connection, month: str, reason: str, actor: str = "USER") -> None:
    """Reopen a CLOSED period with a mandatory audited reason."""
    if not reason or not reason.strip():
        raise ValueError("A reason is required to reopen a closed period.")
    conn.execute("UPDATE periods SET status = 'OPEN' WHERE month = ?", (month,))
    append_audit(conn, actor, "PERIOD_REOPEN", "periods", month, {"reason": reason.strip()})
    bump_db_version(conn)
    conn.commit()
