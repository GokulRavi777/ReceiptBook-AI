"""ReceiptBooks AI — Product Home & Workspace Overview."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

st.set_page_config(
    page_title="ReceiptBooks AI — AI Accounting Copilot",
    page_icon="📒",
    layout="wide",
    initial_sidebar_state="expanded",
)

from app.ui_helpers import get_ui_conn, render_header
from core.money import format_inr

render_header(
    "Workspace Overview",
    "Autonomous double-entry bookkeeping, bank reconciliation, cash forecasting, and financial intelligence for small businesses.",
    "ReceiptBooks AI pairs AI transaction classification with deterministic accounting rules (`V1–V9`), an append-only SQLite ledger, and a SHA-256 audit chain.",
)

# Live workspace snapshot
try:
    conn = get_ui_conn()
    cash_bal = conn.execute(
        "SELECT COALESCE(SUM(debit_paise - credit_paise), 0) FROM v_ledger WHERE account_code IN ('1000', '1010')"
    ).fetchone()[0]
    posted_cnt = conn.execute("SELECT COUNT(DISTINCT entry_id) FROM ledger WHERE status = 'POSTED'").fetchone()[0]
    pending_cnt = conn.execute("SELECT COUNT(*) FROM approval_queue WHERE status = 'PENDING'").fetchone()[0]
    audit_cnt = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    conn.close()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Cash & Bank Position", format_inr(int(cash_bal)))
    m2.metric("Verified Ledger Entries", f"{posted_cnt:,}")
    m3.metric("Pending Human Review", pending_cnt)
    m4.metric("Audited Events (SHA-256)", f"{audit_cnt:,}")
except Exception as exc:
    st.error(f"Could not load workspace summary: {exc}")

st.markdown("<br>", unsafe_allow_html=True)

# Product pillar cards
c1, c2, c3 = st.columns(3)
card_style = (
    "background:#FFFFFF; border:1px solid #E2E8F0; border-radius:12px; padding:20px; "
    "box-shadow:0 2px 6px rgba(11,37,69,0.05); height:100%;"
)

with c1:
    st.markdown(
        f"""
        <div style="{card_style}">
            <div style="font-size:1.3rem; margin-bottom:6px;">⚡ <b>Capture & Guardrails</b></div>
            <p style="color:#475569; font-size:0.9rem;">
                Ingest bank statements, WhatsApp-style messages, and receipts. Every AI proposal is validated
                by 9 deterministic accounting rules before touching the ledger.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Open Command Center →", key="go_cc", use_container_width=True, type="primary"):
        st.switch_page("pages/01_Command_Center.py")

with c2:
    st.markdown(
        f"""
        <div style="{card_style}">
            <div style="font-size:1.3rem; margin-bottom:6px;">🔄 <b>Reconcile & Close</b></div>
            <p style="color:#475569; font-size:0.9rem;">
                Optimal 1-to-1 bank matching, automated P&amp;L / Balance Sheet / Cash Flow statements,
                Excel export, and tamper-evident period locking.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Open Reconciliation →", key="go_rec", use_container_width=True):
        st.switch_page("pages/05_Reconciliation.py")

with c3:
    st.markdown(
        f"""
        <div style="{card_style}">
            <div style="font-size:1.3rem; margin-bottom:6px;">📈 <b>Forecast & Ask Books</b></div>
            <p style="color:#475569; font-size:0.9rem;">
                90-day SARIMAX cash flow forecasting, interactive what-if scenarios, anomaly detection,
                and natural-language Q&amp;A with cited ledger entries.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Open Ask Your Books →", key="go_ask", use_container_width=True):
        st.switch_page("pages/09_Ask_Your_Books.py")
