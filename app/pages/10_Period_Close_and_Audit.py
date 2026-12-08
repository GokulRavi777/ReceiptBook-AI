"""Page 10: Period Close and Audit — Monthly close checklist, lock/reopen, and SHA-256 tamper demo."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.audit import restore_tamper, simulate_tamper, verify_chain
from core.money import format_inr
from core.period_close import get_close_checklist, lock_period, post_monthly_depreciation, reopen_period

st.set_page_config(page_title="Period Close & Audit | ReceiptBooks AI", layout="wide")

render_header(
    "10 · Period Close and Audit",
    "Complete the month-end close checklist, lock fiscal periods, and verify the tamper-evident SHA-256 audit chain.",
    "Every ledger posting, approval, reconciliation, and period lock writes a chained SHA-256 record (`audit_log`). Use **Simulate Tamper** to edit one row and watch **Verify Chain** pinpoint the exact broken ID.",
)

try:
    conn = get_ui_conn()
    tab_close, tab_audit = st.tabs(["Period Close Checklist", "Tamper-Evident Audit Chain"])

    with tab_close:
        months = ["2026-11", "2026-10", "2026-09", "2026-08", "2026-07", "2026-06", "2026-05", "2026-04", "2026-03", "2026-02", "2026-01", "2025-12"]
        sel_m = st.selectbox("Select Fiscal Month", months)
        chk = get_close_checklist(conn, sel_m)

        st.metric("Period Status", chk["status"])

        checks = [
            ("All bank lines matched or ignored", chk["bank_lines_ok"], f"{chk['unmatched_bank_count']} unmatched"),
            ("Approval queue empty for month", chk["approval_queue_ok"], f"{chk['pending_approvals_count']} pending"),
            ("Monthly depreciation posted (₹3,333.33)", chk["depreciation_posted"], "Posted" if chk["depreciation_posted"] else "Missing"),
            ("Trial balance balanced", chk["trial_balance_ok"], "Balanced" if chk["trial_balance_ok"] else "Unbalanced"),
        ]
        for label, ok, detail in checks:
            st.markdown(f"{'✅' if ok else '❌'} **{label}** — {detail}")

        g1, g2, g3 = st.columns(3)
        g1.metric("GST Output Payable (2100)", format_inr(chk["gst_output_paise"]))
        g2.metric("GST Input Credit (1100)", format_inr(chk["gst_input_paise"]))
        g3.metric("Net GST Payable", format_inr(chk["gst_net_payable_paise"]))

        c_act1, c_act2 = st.columns(2)
        if not chk["depreciation_posted"]:
            if c_act1.button("Post Monthly Depreciation Adjustment", type="primary"):
                eid = post_monthly_depreciation(conn, sel_m)
                st.success(f"Posted depreciation entry #{eid} for {sel_m}.")
                st.rerun()

        if chk["status"] == "OPEN":
            if c_act2.button("Lock Period (CLOSED)", disabled=not chk["can_lock"], type="primary"):
                lock_period(conn, sel_m)
                st.success(f"Period {sel_m} is now CLOSED and audited.")
                st.rerun()
        else:
            reason = st.text_input("Reason to Reopen Closed Period")
            if st.button("Reopen Period"):
                try:
                    reopen_period(conn, sel_m, reason)
                    st.warning(f"Period {sel_m} reopened.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with tab_audit:
        ac1, ac2, ac3 = st.columns(3)
        if ac1.button("Verify Audit Chain", type="primary"):
            res = verify_chain(conn)
            if res["valid"]:
                st.success(f"Audit chain VALID across all {res['total']} records.")
            else:
                st.error(f"TAMPER DETECTED at audit_log id={res['broken_id']}: {res['reason']}")

        if ac2.button("Run Tamper Test"):
            info = simulate_tamper(conn)
            st.warning(f"Modified audit_log row id={info['tampered_id']} (backup saved). Click 'Verify Audit Chain' to detect it.")

        if ac3.button("Restore Tampered Row"):
            if restore_tamper(conn):
                st.success("Restored original audit_log row from backup.")
            else:
                st.info("No active tamper backup found.")

        recent_audit = pd.read_sql_query(
            "SELECT id, ts, actor, action, entity, entity_id, substr(hash, 1, 16) || '...' AS hash_prefix FROM audit_log ORDER BY id DESC LIMIT 30",
            conn,
        )
        st.dataframe(recent_audit, use_container_width=True, hide_index=True)

    conn.close()
except Exception as exc:
    st.error(f"Error in Period Close & Audit: {exc}")
