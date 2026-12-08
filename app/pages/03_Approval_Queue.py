"""Page 03: Approval Queue — Review, inline edit, bulk-approve, and corrections learning loop."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.approval import approve_item, bulk_approve_low_risk, list_pending, reject_item
from core.coa import CHART_OF_ACCOUNTS
from core.money import format_inr

st.set_page_config(page_title="Approval Queue | ReceiptBooks AI", layout="wide")

render_header(
    "03 · Approval Queue",
    "Review flagged or rejected proposals, edit accounts/amounts inline, and train the corrections memory.",
    "Items with `REVIEW` flags (low confidence, duplicate, outlier) or `BLOCK` failures land here. Editing an item's account stores a `corrections` rule so future transactions from the same counterparty classify automatically.",
)

acct_options = [f"{a.code} — {a.name}" for a in CHART_OF_ACCOUNTS]
code_to_label = {a.code: f"{a.code} — {a.name}" for a in CHART_OF_ACCOUNTS}

try:
    conn = get_ui_conn()
    pending = list_pending(conn)

    col_top1, col_top2 = st.columns([1, 3])
    col_top1.metric("Pending Items", len(pending))
    if col_top2.button("Bulk-Approve Low-Risk Items (excludes duplicates & outliers)"):
        res = bulk_approve_low_risk(conn)
        st.success(f"Bulk-approved {res['approved_count']} item(s); skipped {res['skipped_count']} high-risk item(s).")
        conn.close()
        st.rerun()

    if not pending:
        st.success("Approval queue is empty! All items have been reviewed.")
    else:
        for item in pending[:30]:
            qid = item["id"]
            prop = item["proposal"]
            val = item["validation"]
            with st.expander(f"Queue #{qid} | {prop['date']} | {prop['narration'][:70]} | Decision: {val['decision']}", expanded=False):
                c_left, c_right = st.columns(2)
                with c_left:
                    st.markdown("**AI Proposal**")
                    st.caption(f"Confidence: {prop['confidence']} | Mode: {prop['payment_mode']} | Counterparty: {prop.get('counterparty', '')}")
                    st.caption(f"Reasoning: {prop.get('reasoning', '')}")
                    lines_df = pd.DataFrame(
                        [
                            {
                                "Account": code_to_label.get(l["account_code"], l["account_code"]),
                                "Debit": format_inr(l["debit_paise"]),
                                "Credit": format_inr(l["credit_paise"]),
                            }
                            for l in prop["lines"]
                        ]
                    )
                    st.dataframe(lines_df, use_container_width=True, hide_index=True)

                with c_right:
                    st.markdown("**Rules Engine Results**")
                    for r in val["results"]:
                        if not r["passed"]:
                            icon = "🛑" if r["severity"] == "BLOCK" else "⚠️"
                            st.markdown(f"{icon} **{r['rule']} ({r['severity']})**: {r['message']}")
                    passed_cnt = sum(1 for r in val["results"] if r["passed"])
                    st.caption(f"{passed_cnt}/{len(val['results'])} rules passed.")

                # Inline Edit & Actions
                st.markdown("**Inline Edit & Action**")
                total_amt = sum(l["debit_paise"] for l in prop["lines"])
                default_debit_code = next((l["account_code"] for l in prop["lines"] if l["debit_paise"] > 0), "5900")
                default_credit_code = next((l["account_code"] for l in prop["lines"] if l["credit_paise"] > 0), "1010")

                ec1, ec2, ec3 = st.columns(3)
                new_dr = ec1.selectbox(
                    "Debit Account",
                    acct_options,
                    index=acct_options.index(code_to_label.get(default_debit_code, acct_options[0])) if default_debit_code in code_to_label else 0,
                    key=f"dr_{qid}",
                )
                new_cr = ec2.selectbox(
                    "Credit Account",
                    acct_options,
                    index=acct_options.index(code_to_label.get(default_credit_code, acct_options[1])) if default_credit_code in code_to_label else 1,
                    key=f"cr_{qid}",
                )
                new_amt_rupees = ec3.number_input(
                    "Amount (₹)",
                    min_value=0.01,
                    value=float(total_amt / 100.0) if total_amt > 0 else 100.0,
                    step=10.0,
                    key=f"amt_{qid}",
                )
                note = st.text_input("Reviewer Note", key=f"note_{qid}")

                b1, b2, b3 = st.columns(3)
                if b1.button("Approve As-Is", key=f"app_{qid}"):
                    try:
                        approve_item(conn, qid, note=note or "Approved as proposed")
                        st.success(f"Approved Queue #{qid}")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
                if b2.button("Save Edit & Approve (Learn)", key=f"edit_{qid}", type="primary"):
                    try:
                        dr_code = new_dr.split(" — ")[0]
                        cr_code = new_cr.split(" — ")[0]
                        paise = int(round(new_amt_rupees * 100))
                        res = approve_item(
                            conn,
                            qid,
                            edited_lines=[
                                {"account_code": dr_code, "debit_paise": paise, "credit_paise": 0},
                                {"account_code": cr_code, "debit_paise": 0, "credit_paise": paise},
                            ],
                            note=note or "Edited inline",
                        )
                        st.success(
                            f"Posted Entry #{res['entry_id']}! Learned rule: '{res['learned_pattern']}' -> {res['learned_account']}"
                        )
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
                if b3.button("Reject", key=f"rej_{qid}"):
                    reject_item(conn, qid, note=note or "Rejected by reviewer")
                    st.warning(f"Rejected Queue #{qid}")
                    st.rerun()

    st.divider()
    st.subheader("Learned Corrections Memory")
    corr_df = pd.read_sql_query("SELECT id, pattern, account_code, created_at FROM corrections ORDER BY id DESC", conn)
    if corr_df.empty:
        st.caption("No corrections recorded yet. Edit an item above to see the learning loop in action.")
    else:
        st.dataframe(corr_df, use_container_width=True, hide_index=True)

    conn.close()
except Exception as exc:
    st.error(f"Error loading Approval Queue: {exc}")
