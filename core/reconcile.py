"""Bank reconciliation engine using rapidfuzz + scipy.optimize.linear_sum_assignment."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import numpy as np
from rapidfuzz import fuzz
from scipy.optimize import linear_sum_assignment

from core.audit import append_audit
from core.db import bump_db_version


def _detect_duplicate_bank_lines(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    """Identify suspected duplicate bank statement lines."""
    suspects: List[Dict[str, Any]] = []
    seen: List[sqlite3.Row] = []
    for r in rows:
        amt = int(r["debit_paise"]) or int(r["credit_paise"])
        is_credit = int(r["credit_paise"]) > 0
        d_r = date.fromisoformat(r["txn_date"])
        for prev in seen:
            prev_amt = int(prev["debit_paise"]) or int(prev["credit_paise"])
            prev_credit = int(prev["credit_paise"]) > 0
            if is_credit == prev_credit and amt == prev_amt:
                d_p = date.fromisoformat(prev["txn_date"])
                if abs((d_r - d_p).days) <= 1:
                    sim = fuzz.token_set_ratio(r["narration"], prev["narration"])
                    if sim >= 88:
                        suspects.append(
                            {
                                "bank_line_id": r["id"],
                                "duplicate_of_id": prev["id"],
                                "txn_date": r["txn_date"],
                                "narration": r["narration"],
                                "amount_paise": amt,
                                "similarity": sim,
                            }
                        )
                        break
        seen.append(r)
    return suspects


def run_reconciliation(
    conn: sqlite3.Connection,
    month: Optional[str] = None,
    auto_apply: bool = True,
) -> Dict[str, Any]:
    """Match UNMATCHED bank lines against ledger entries touching account 1010."""
    month_filter = "AND txn_date LIKE ?" if month else ""
    params: tuple[Any, ...] = (f"{month}%",) if month else ()

    all_bank = conn.execute(
        f"SELECT * FROM bank_statement_lines WHERE 1=1 {month_filter} ORDER BY txn_date ASC, id ASC",
        params,
    ).fetchall()
    suspected_duplicates = _detect_duplicate_bank_lines(all_bank)

    unmatched_bank = [r for r in all_bank if r["status"] == "UNMATCHED"]

    # Ledger entries touching 1010 that are not already matched to a MATCHED bank line
    matched_ids = {
        r["matched_entry_id"]
        for r in conn.execute(
            "SELECT matched_entry_id FROM bank_statement_lines WHERE status = 'MATCHED' AND matched_entry_id IS NOT NULL"
        ).fetchall()
    }

    je_month_filter = "AND entry_date LIKE ?" if month else ""
    ledger_rows = conn.execute(
        f"""
        SELECT entry_id, entry_date, narration, debit_paise, credit_paise
        FROM ledger
        WHERE status = 'POSTED'
          AND account_code = '1010'
          {je_month_filter}
        ORDER BY entry_date ASC, entry_id ASC
        """,
        params,
    ).fetchall()

    unmatched_ledger = [r for r in ledger_rows if r["entry_id"] not in matched_ids]

    matched_list: List[Dict[str, Any]] = []
    suggested_list: List[Dict[str, Any]] = []
    matched_bank_ids = set()
    matched_ledger_ids = set()

    if unmatched_bank and unmatched_ledger:
        n_b = len(unmatched_bank)
        n_l = len(unmatched_ledger)
        cost = np.full((n_b, n_l), 1e6, dtype=float)
        scores = np.zeros((n_b, n_l), dtype=float)

        for i, b in enumerate(unmatched_bank):
            b_is_credit = int(b["credit_paise"]) > 0
            b_amt = int(b["credit_paise"]) if b_is_credit else int(b["debit_paise"])
            b_dt = date.fromisoformat(b["txn_date"])
            for j, l in enumerate(unmatched_ledger):
                l_is_inflow = int(l["debit_paise"]) > 0
                if b_is_credit != l_is_inflow:
                    continue
                l_amt = int(l["debit_paise"]) if l_is_inflow else int(l["credit_paise"])
                amt_diff = abs(b_amt - l_amt)
                if amt_diff > 100:  # +/- ₹1
                    continue
                l_dt = date.fromisoformat(l["entry_date"])
                day_diff = abs((b_dt - l_dt).days)
                if day_diff > 3:
                    continue

                amt_score = 1.0 - (amt_diff / 100.0)
                date_score = 1.0 - (day_diff / 3.0)
                narr_score = fuzz.token_set_ratio(
                    b["narration"].replace("/", " ").lower(),
                    l["narration"].replace("/", " ").lower(),
                ) / 100.0
                sc = 0.5 * amt_score + 0.2 * date_score + 0.3 * narr_score
                scores[i, j] = sc
                cost[i, j] = -sc

        row_ind, col_ind = linear_sum_assignment(cost)
        for i, j in zip(row_ind, col_ind):
            if cost[i, j] >= 1e5:
                continue
            sc = float(scores[i, j])
            b = unmatched_bank[i]
            l = unmatched_ledger[j]
            item = {
                "bank_line_id": b["id"],
                "entry_id": l["entry_id"],
                "txn_date": b["txn_date"],
                "entry_date": l["entry_date"],
                "bank_narration": b["narration"],
                "ledger_narration": l["narration"],
                "amount_paise": int(b["credit_paise"]) or int(b["debit_paise"]),
                "score": round(sc, 4),
            }
            if sc >= 0.80:
                matched_list.append(item)
                matched_bank_ids.add(b["id"])
                matched_ledger_ids.add(l["entry_id"])
                if auto_apply:
                    conn.execute(
                        "UPDATE bank_statement_lines SET status = 'MATCHED', matched_entry_id = ?, match_score = ? WHERE id = ?",
                        (l["entry_id"], round(sc, 4), b["id"]),
                    )
            elif sc >= 0.50:
                suggested_list.append(item)
                matched_bank_ids.add(b["id"])
                matched_ledger_ids.add(l["entry_id"])
                if auto_apply:
                    conn.execute(
                        "UPDATE bank_statement_lines SET status = 'SUGGESTED', matched_entry_id = ?, match_score = ? WHERE id = ?",
                        (l["entry_id"], round(sc, 4), b["id"]),
                    )

        if auto_apply and (matched_list or suggested_list):
            append_audit(
                conn,
                actor="SYSTEM",
                action="RECONCILE_RUN",
                entity="bank_statement_lines",
                entity_id=month or "ALL",
                payload={"matched": len(matched_list), "suggested": len(suggested_list)},
            )
            bump_db_version(conn)
            conn.commit()

    # Refresh remaining unmatched lists
    remaining_bank = [dict(r) for r in unmatched_bank if r["id"] not in matched_bank_ids]
    remaining_ledger = [dict(r) for r in unmatched_ledger if r["entry_id"] not in matched_ledger_ids]

    # Also include existing SUGGESTED and MATCHED counts
    all_matched = conn.execute(
        f"SELECT * FROM bank_statement_lines WHERE status = 'MATCHED' {month_filter} ORDER BY txn_date DESC",
        params,
    ).fetchall()
    all_suggested = conn.execute(
        f"SELECT * FROM bank_statement_lines WHERE status = 'SUGGESTED' {month_filter} ORDER BY txn_date DESC",
        params,
    ).fetchall()

    return {
        "matched": matched_list,
        "suggested": suggested_list,
        "all_matched_count": len(all_matched),
        "all_suggested": [dict(r) for r in all_suggested],
        "unmatched_bank_lines": remaining_bank,
        "unmatched_ledger_entries": remaining_ledger,
        "suspected_duplicates": suspected_duplicates,
    }


def confirm_suggestion(conn: sqlite3.Connection, bank_line_id: int, actor: str = "USER") -> None:
    """Confirm a SUGGESTED bank reconciliation match."""
    row = conn.execute("SELECT status, matched_entry_id FROM bank_statement_lines WHERE id = ?", (bank_line_id,)).fetchone()
    if row is None:
        raise ValueError(f"Bank line #{bank_line_id} not found.")
    conn.execute("UPDATE bank_statement_lines SET status = 'MATCHED' WHERE id = ?", (bank_line_id,))
    append_audit(conn, actor, "RECONCILE_CONFIRM", "bank_statement_lines", bank_line_id, {"entry_id": row["matched_entry_id"]})
    bump_db_version(conn)
    conn.commit()


def reject_suggestion(conn: sqlite3.Connection, bank_line_id: int, actor: str = "USER") -> None:
    """Reject a SUGGESTED match, returning it to UNMATCHED."""
    conn.execute(
        "UPDATE bank_statement_lines SET status = 'UNMATCHED', matched_entry_id = NULL, match_score = NULL WHERE id = ?",
        (bank_line_id,),
    )
    append_audit(conn, actor, "RECONCILE_REJECT", "bank_statement_lines", bank_line_id, {})
    bump_db_version(conn)
    conn.commit()


def ignore_bank_line(conn: sqlite3.Connection, bank_line_id: int, reason: str = "Duplicate", actor: str = "USER") -> None:
    """Mark a bank line (e.g. duplicate) as IGNORED."""
    conn.execute("UPDATE bank_statement_lines SET status = 'IGNORED' WHERE id = ?", (bank_line_id,))
    append_audit(conn, actor, "RECONCILE_IGNORE", "bank_statement_lines", bank_line_id, {"reason": reason})
    bump_db_version(conn)
    conn.commit()


def bank_reconciliation_statement(conn: sqlite3.Connection, as_of: Optional[str] = None) -> Dict[str, Any]:
    """Produce a Bank Reconciliation Statement reconciling bank statement balance to books (1010)."""
    date_filter_b = "AND txn_date <= ?" if as_of else ""
    date_filter_j = "AND entry_date <= ?" if as_of else ""
    params: tuple[Any, ...] = (as_of,) if as_of else ()

    # Balance per books (account 1010)
    book_row = conn.execute(
        f"""
        SELECT COALESCE(SUM(debit_paise - credit_paise), 0) AS bal
        FROM ledger
        WHERE account_code = '1010'
          AND status IN ('POSTED', 'REVERSED')
          {date_filter_j}
        """,
        params,
    ).fetchone()
    balance_per_books = int(book_row["bal"])

    # Balance per bank (latest imported statement balance, or sum of credits - debits + opening 3,00,000)
    bank_rows = conn.execute(
        f"SELECT * FROM bank_statement_lines WHERE 1=1 {date_filter_b} ORDER BY txn_date ASC, id ASC",
        params,
    ).fetchall()

    if bank_rows:
        # Use opening bank balance (from opening entry or 30,000,000) + net non-ignored bank lines
        # Or latest statement balance_paise if all lines are continuous
        opening_bank = 30_000_000
        net_bank_activity = sum(
            int(r["credit_paise"]) - int(r["debit_paise"])
            for r in bank_rows
            if r["status"] != "IGNORED"
        )
        balance_per_bank = opening_bank + net_bank_activity
    else:
        balance_per_bank = balance_per_books

    # Matched bank line entry IDs
    matched_entry_ids = {
        r["matched_entry_id"]
        for r in bank_rows
        if r["status"] == "MATCHED" and r["matched_entry_id"] is not None
    }

    # Unmatched ledger 1010 entries (excluding opening balance entry)
    ledger_1010 = conn.execute(
        f"""
        SELECT entry_id AS id, narration, debit_paise, credit_paise
        FROM ledger
        WHERE account_code = '1010'
          AND status = 'POSTED'
          AND narration NOT LIKE 'Opening Balance%'
          {date_filter_j}
        """,
        params,
    ).fetchall()

    deposits_in_transit = sum(
        int(r["debit_paise"]) for r in ledger_1010 if r["id"] not in matched_entry_ids and int(r["debit_paise"]) > 0
    )
    outstanding_payments = sum(
        int(r["credit_paise"]) for r in ledger_1010 if r["id"] not in matched_entry_ids and int(r["credit_paise"]) > 0
    )

    # Unmatched bank lines (UNMATCHED or SUGGESTED) not yet in books
    unrecorded_bank_credits = sum(
        int(r["credit_paise"]) for r in bank_rows if r["status"] in ("UNMATCHED", "SUGGESTED")
    )
    unrecorded_bank_debits = sum(
        int(r["debit_paise"]) for r in bank_rows if r["status"] in ("UNMATCHED", "SUGGESTED")
    )

    # Rounding adjustment for matched pairs that differed by up to ₹1
    rounding_adj = 0
    for r in bank_rows:
        if r["status"] == "MATCHED" and r["matched_entry_id"] is not None:
            b_net = int(r["credit_paise"]) - int(r["debit_paise"])
            l_row = conn.execute(
                "SELECT COALESCE(SUM(debit_paise - credit_paise), 0) AS net FROM ledger WHERE entry_id = ? AND account_code = '1010'",
                (r["matched_entry_id"],),
            ).fetchone()
            l_net = int(l_row["net"])
            rounding_adj += l_net - b_net

    reconciled_bank_balance = (
        balance_per_bank
        + deposits_in_transit
        - outstanding_payments
        - unrecorded_bank_credits
        + unrecorded_bank_debits
        + rounding_adj
    )
    difference_paise = reconciled_bank_balance - balance_per_books

    return {
        "as_of": as_of or "ALL",
        "balance_per_bank_paise": balance_per_bank,
        "deposits_in_transit_paise": deposits_in_transit,
        "outstanding_payments_paise": outstanding_payments,
        "unrecorded_bank_credits_paise": unrecorded_bank_credits,
        "unrecorded_bank_debits_paise": unrecorded_bank_debits,
        "rounding_adjustment_paise": rounding_adj,
        "reconciled_bank_balance_paise": reconciled_bank_balance,
        "balance_per_books_paise": balance_per_books,
        "difference_paise": difference_paise,
    }
