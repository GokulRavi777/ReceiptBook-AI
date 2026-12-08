"""Page 04: Ledger and Trial Balance — Journal explorer, reversals, account ledger, trial balance."""

from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.coa import CHART_OF_ACCOUNTS
from core.ledger import account_ledger, reverse_entry, trial_balance
from core.money import format_inr

st.set_page_config(page_title="Ledger & Trial Balance | ReceiptBooks AI", layout="wide")

render_header(
    "04 · Ledger and Trial Balance",
    "Explore append-only double-entry journal entries, inspect AI reasoning & audit trail, reverse entries, and verify trial balance.",
    "Every posted entry is immutable. Corrections create a linked `REVERSAL` entry (`reverses_entry_id`). Trial balance sums all posted and reversed entries so debits always equal credits.",
)

try:
    conn = get_ui_conn()
    tab_j, tab_a, tab_tb = st.tabs(["Journal Explorer", "Account Ledger", "Trial Balance"])

    with tab_j:
        fc1, fc2, fc3 = st.columns(3)
        search_txt = fc1.text_input("Search narration")
        source_flt = fc2.selectbox("Source", ["ALL", "BANK", "MESSAGE", "RECEIPT", "MANUAL", "ADJUSTMENT", "REVERSAL"])
        month_flt = fc3.text_input("Month (YYYY-MM, optional)")

        clauses = ["1=1"]
        params = []
        if search_txt.strip():
            clauses.append("LOWER(narration) LIKE ?")
            params.append(f"%{search_txt.strip().lower()}%")
        if source_flt != "ALL":
            clauses.append("source = ?")
            params.append(source_flt)
        if month_flt.strip():
            clauses.append("substr(entry_date, 1, 7) = ?")
            params.append(month_flt.strip())

        je_df = pd.read_sql_query(
            f"""
            SELECT entry_id AS id, MIN(entry_date) AS entry_date, MIN(narration) AS narration,
                   MIN(source) AS source, MIN(status) AS status, MIN(confidence) AS confidence,
                   MIN(created_by) AS created_by
            FROM ledger
            WHERE {' AND '.join(clauses)}
            GROUP BY entry_id
            ORDER BY entry_date DESC, entry_id DESC
            LIMIT 100
            """,
            conn,
            params=tuple(params),
        )
        st.dataframe(je_df, use_container_width=True, hide_index=True)

        if not je_df.empty:
            sel_id = st.number_input("Inspect Entry ID", min_value=1, value=int(je_df.iloc[0]["id"]), step=1)
            lines = conn.execute(
                """
                SELECT l.*, a.name
                FROM ledger l JOIN accounts a ON l.account_code = a.code
                WHERE l.entry_id = ?
                ORDER BY l.id ASC
                """,
                (int(sel_id),),
            ).fetchall()
            if lines:
                entry = lines[0]
                st.markdown(f"**Entry #{entry['entry_id']}** | Date: `{entry['entry_date']}` | Status: `{entry['status']}` | Source: `{entry['source']}`")
                st.caption(f"AI Reasoning: {entry['ai_reasoning'] or 'N/A'}")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Code": l["account_code"],
                                "Account": l["name"],
                                "Debit": format_inr(l["debit_paise"]),
                                "Credit": format_inr(l["credit_paise"]),
                            }
                            for l in lines
                        ]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
                if entry["rule_results_json"]:
                    with st.expander("Rule Results"):
                        st.json(json.loads(entry["rule_results_json"]))

                if entry["status"] == "POSTED":
                    rev_reason = st.text_input("Reversal Reason", value="Correction / Duplicate")
                    if st.button("Reverse Entry", type="secondary"):
                        try:
                            rev_id = reverse_entry(conn, int(sel_id), reason=rev_reason)
                            st.success(f"Created reversal entry #{rev_id} linked to #{sel_id}.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))

    with tab_a:
        acct_opts = [f"{a.code} — {a.name}" for a in CHART_OF_ACCOUNTS]
        sel_acct = st.selectbox("Select Account", acct_opts)
        code = sel_acct.split(" — ")[0]
        al_rows = account_ledger(conn, code)
        if al_rows:
            df_al = pd.DataFrame(
                [
                    {
                        "Entry ID": r["entry_id"],
                        "Date": r["entry_date"],
                        "Narration": r["narration"],
                        "Debit": format_inr(r["debit_paise"]),
                        "Credit": format_inr(r["credit_paise"]),
                        "Running Balance": format_inr(r["running_balance_paise"]),
                    }
                    for r in al_rows
                ]
            )
            st.dataframe(df_al, use_container_width=True, hide_index=True)
        else:
            st.info("No entries for this account yet.")

    with tab_tb:
        as_of = st.text_input("As of Date (YYYY-MM-DD, blank for all)", value="")
        tb = trial_balance(conn, as_of=as_of.strip() or None)
        tot_d = sum(r["total_debit_paise"] for r in tb)
        tot_c = sum(r["total_credit_paise"] for r in tb)
        c1, c2, c3 = st.columns(3)
        c1.metric("Total Debits", format_inr(tot_d))
        c2.metric("Total Credits", format_inr(tot_c))
        c3.metric("Difference (Must be ₹0.00)", format_inr(tot_d - tot_c))

        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Code": r["code"],
                        "Account": r["name"],
                        "Type": r["type"],
                        "Debit": format_inr(r["total_debit_paise"]),
                        "Credit": format_inr(r["total_credit_paise"]),
                        "Net Balance": format_inr(r["net_balance_paise"]),
                    }
                    for r in tb
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    conn.close()
except Exception as exc:
    st.error(f"Error loading Ledger: {exc}")
