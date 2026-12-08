"""Page 05: Bank Reconciliation — Matching, suggestions, duplicates, and BRS."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.money import format_inr
from core.pipeline import process
from core.reconcile import (
    bank_reconciliation_statement,
    confirm_suggestion,
    ignore_bank_line,
    reject_suggestion,
    run_reconciliation,
)

st.set_page_config(page_title="Reconciliation | ReceiptBooks AI", layout="wide")

render_header(
    "05 · Bank Reconciliation",
    "Match bank statement lines to ledger entries (1010) using fuzzy narration + scipy optimal assignment.",
    "Score = 0.5 amount + 0.2 date proximity + 0.3 rapidfuzz narration. `>= 0.80` auto-matches; `0.50–0.80` is suggested for confirmation; `< 0.50` stays unmatched.",
)

try:
    conn = get_ui_conn()
    months = ["ALL", "2026-11", "2026-10", "2026-09", "2026-08", "2026-07", "2026-06", "2026-05", "2026-04", "2026-03", "2026-02", "2026-01", "2025-12"]
    sel_month = st.selectbox("Filter Month", months)
    month_arg = None if sel_month == "ALL" else sel_month

    if st.button("Run Reconciliation Engine", type="primary"):
        res = run_reconciliation(conn, month=month_arg, auto_apply=True)
        st.success(f"Matched {len(res['matched'])} new line(s), {len(res['suggested'])} suggested.")
        st.rerun()

    res = run_reconciliation(conn, month=month_arg, auto_apply=False)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Matched", res["all_matched_count"])
    c2.metric("Suggested (Pending)", len(res["all_suggested"]))
    c3.metric("Unmatched Bank Lines", len(res["unmatched_bank_lines"]))
    c4.metric("Suspected Duplicates", len(res["suspected_duplicates"]))

    # Suggested Matches
    if res["all_suggested"]:
        st.subheader("Suggested Matches (Score 0.50–0.80)")
        for s in res["all_suggested"][:20]:
            amt = s["credit_paise"] or s["debit_paise"]
            col1, col2, col3 = st.columns([5, 1, 1])
            col1.markdown(f"**Bank #{s['id']}** (`{s['txn_date']}`): {s['narration']} — **{format_inr(amt)}** ↔ Ledger #{s['matched_entry_id']} (score: {s['match_score']})")
            if col2.button("Confirm", key=f"conf_{s['id']}"):
                confirm_suggestion(conn, s["id"])
                st.rerun()
            if col3.button("Reject", key=f"rej_s_{s['id']}"):
                reject_suggestion(conn, s["id"])
                st.rerun()

    # Suspected Duplicates
    if res["suspected_duplicates"]:
        st.subheader("Suspected Duplicate Bank Lines")
        for d in res["suspected_duplicates"][:15]:
            dc1, dc2 = st.columns([5, 1])
            dc1.markdown(f"**Bank #{d['bank_line_id']}** (`{d['txn_date']}`): {d['narration']} — {format_inr(d['amount_paise'])} (similar to #{d['duplicate_of_id']}, {d['similarity']:.0f}%)")
            if dc2.button("Ignore", key=f"ign_{d['bank_line_id']}"):
                ignore_bank_line(conn, d["bank_line_id"])
                st.rerun()

    # Unmatched Bank Lines
    if res["unmatched_bank_lines"]:
        st.subheader("Unmatched Bank Lines")
        if st.button("Send Unmatched Bank Lines through AI Pipeline"):
            items = [
                {
                    "source": "BANK",
                    "source_ref": b["import_hash"],
                    "bank_line_id": b["id"],
                    "date": b["txn_date"],
                    "narration": b["narration"],
                    "debit_paise": b["debit_paise"],
                    "credit_paise": b["credit_paise"],
                }
                for b in res["unmatched_bank_lines"]
            ]
            p_res = process(conn, items)
            st.success(f"Pipeline processed unmatched bank lines: {p_res['counts']}")
            st.rerun()

        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "ID": b["id"],
                        "Date": b["txn_date"],
                        "Narration": b["narration"],
                        "Debit": format_inr(b["debit_paise"]),
                        "Credit": format_inr(b["credit_paise"]),
                    }
                    for b in res["unmatched_bank_lines"][:30]
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    st.divider()
    st.subheader("Bank Reconciliation Statement (BRS)")
    brs = bank_reconciliation_statement(conn)
    brs_rows = [
        ("Balance per Bank Statement", format_inr(brs["balance_per_bank_paise"])),
        ("(+) Deposits in Transit (in books, not yet on bank)", format_inr(brs["deposits_in_transit_paise"])),
        ("(-) Outstanding Payments (in books, not yet on bank)", format_inr(brs["outstanding_payments_paise"])),
        ("(-) Unrecorded Bank Credits (unmatched)", format_inr(brs["unrecorded_bank_credits_paise"])),
        ("(+) Unrecorded Bank Debits (unmatched)", format_inr(brs["unrecorded_bank_debits_paise"])),
        ("(+/-) Rounding Adjustment (<= ₹1 matches)", format_inr(brs["rounding_adjustment_paise"])),
        ("Reconciled Bank Balance", format_inr(brs["reconciled_bank_balance_paise"])),
        ("Balance per Books (Account 1010)", format_inr(brs["balance_per_books_paise"])),
        ("Difference (Must be ₹0.00)", format_inr(brs["difference_paise"])),
    ]
    st.table(pd.DataFrame(brs_rows, columns=["Line Item", "Amount"]))

    conn.close()
except Exception as exc:
    st.error(f"Error in Reconciliation: {exc}")
