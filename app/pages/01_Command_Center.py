"""Page 01: Command Center — KPIs, trends, and one-click Full Demo Pipeline."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from app.ui_helpers import current_db_version, get_ui_conn, render_header
from core.anomaly import detect_anomalies
from core.db import ROOT_DIR, get_connection
from core.ingest import import_bank_csv, load_messages_jsonl
from core.money import format_inr
from core.pipeline import process
from core.providers.mock import MockProvider
from core.reconcile import run_reconciliation

st.set_page_config(page_title="Command Center | ReceiptBooks AI", layout="wide")

render_header(
    "01 · Command Center",
    "Executive overview of cash, monthly P&L, open operational queues, and financial trends.",
    "Aggregates live SQLite ledger balances (`v_monthly_pnl`, `journal_lines`), approval queue, bank lines, and anomaly counts. Cached by `DB_VERSION`.",
)


@st.cache_data
def _load_dashboard_data(db_version: int):
    conn = get_connection(read_only=True)
    try:
        cash = conn.execute(
            "SELECT COALESCE(SUM(debit_paise - credit_paise), 0) FROM v_ledger WHERE account_code IN ('1000', '1010')"
        ).fetchone()[0]
        ar = conn.execute(
            "SELECT COALESCE(SUM(debit_paise - credit_paise), 0) FROM v_ledger WHERE account_code = '1200'"
        ).fetchone()[0]
        ap = conn.execute(
            "SELECT COALESCE(SUM(credit_paise - debit_paise), 0) FROM v_ledger WHERE account_code = '2000'"
        ).fetchone()[0]
        pending = conn.execute("SELECT COUNT(*) FROM approval_queue WHERE status = 'PENDING'").fetchone()[0]
        unrec = conn.execute("SELECT COUNT(*) FROM bank_statement_lines WHERE status = 'UNMATCHED'").fetchone()[0]

        pnl_df = pd.read_sql_query("SELECT * FROM v_monthly_pnl ORDER BY month ASC", conn)
        cash_df = pd.read_sql_query(
            """
            SELECT entry_date, SUM(debit_paise - credit_paise) AS net_paise
            FROM v_ledger WHERE account_code IN ('1000', '1010')
            GROUP BY entry_date ORDER BY entry_date ASC
            """,
            conn,
        )
        anom = detect_anomalies(conn)
        return {
            "cash": int(cash),
            "ar": int(ar),
            "ap": int(ap),
            "pending": int(pending),
            "unrec": int(unrec),
            "anomalies": anom["summary"]["flagged_count"],
            "pnl_df": pnl_df,
            "cash_df": cash_df,
        }
    finally:
        conn.close()


try:
    data = _load_dashboard_data(current_db_version())
    pnl_df: pd.DataFrame = data["pnl_df"]

    latest_month = pnl_df["month"].max() if not pnl_df.empty else "2026-10"
    m_sub = pnl_df[pnl_df["month"] == latest_month] if not pnl_df.empty else pd.DataFrame()
    month_rev = int(m_sub[m_sub["account_type"] == "Income"]["net_credit_paise"].sum()) if not m_sub.empty else 0
    month_exp = int(m_sub[m_sub["account_type"] == "Expense"]["net_debit_paise"].sum()) if not m_sub.empty else 0
    month_profit = month_rev - month_exp

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Cash & Bank Balance", format_inr(data["cash"]))
    c2.metric(f"Revenue ({latest_month})", format_inr(month_rev))
    c3.metric(f"Net Profit ({latest_month})", format_inr(month_profit))
    c4.metric("Receivables / Payables", f"{format_inr(data['ar'])} / {format_inr(data['ap'])}")

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Pending Approvals", data["pending"])
    c6.metric("Unreconciled Bank Lines", data["unrec"])
    c7.metric("Flagged Anomalies", data["anomalies"])
    c8.metric("Processed Months", pnl_df["month"].nunique() if not pnl_df.empty else 0)

    st.divider()
    if st.button("Process Pending Month (November 2026) & Reconcile", type="primary"):
        prog = st.progress(0, text="Loading November 2026 bank statement & messages...")
        conn = get_ui_conn()
        try:
            mock_dir = ROOT_DIR / "data" / "mock"
            bank_imp = import_bank_csv(conn, mock_dir / "november_bank_statement.csv")
            prog.progress(25, text=f"Processing {bank_imp['imported_count']} November bank lines...")
            prov = MockProvider(error_rate=0.0)
            b_res = process(conn, bank_imp["items"], provider=prov)

            prog.progress(60, text="Processing November cash messages...")
            msgs = [m for m in load_messages_jsonl(mock_dir / "november_messages.jsonl") if "cash" in m["text"].lower()]
            m_res = process(conn, msgs, provider=prov)

            prog.progress(85, text="Running bank reconciliation for 2026-11...")
            r_res = run_reconciliation(conn, month="2026-11", auto_apply=True)
            prog.progress(100, text="Done!")
            st.success(
                f"November 2026 processed! Bank: {b_res['counts']}, Messages: {m_res['counts']}, "
                f"Reconciled: {len(r_res['matched'])} matched, {len(r_res['suggested'])} suggested."
            )
            st.rerun()
        finally:
            conn.close()

    if not pnl_df.empty:
        col_l, col_r = st.columns(2)
        with col_l:
            rev_m = pnl_df[pnl_df["account_type"] == "Income"].groupby("month")["net_credit_paise"].sum() / 100.0
            exp_m = pnl_df[pnl_df["account_type"] == "Expense"].groupby("month")["net_debit_paise"].sum() / 100.0
            trend = pd.DataFrame({"Revenue (₹)": rev_m, "Expense (₹)": exp_m}).fillna(0).reset_index()
            fig = px.bar(
                trend,
                x="month",
                y=["Revenue (₹)", "Expense (₹)"],
                barmode="group",
                title="Monthly Revenue vs Expense (₹)",
                color_discrete_sequence=["#13A89E", "#0B2545"],
                template="plotly_white",
            )
            fig.update_layout(margin=dict(l=20, r=20, t=45, b=20), legend_title_text="")
            st.plotly_chart(fig, use_container_width=True)

        with col_r:
            exp_mix = (
                pnl_df[pnl_df["account_type"] == "Expense"]
                .groupby("account_name")["net_debit_paise"]
                .sum()
                .reset_index()
            )
            exp_mix["Amount (₹)"] = exp_mix["net_debit_paise"] / 100.0
            fig2 = px.pie(
                exp_mix,
                names="account_name",
                values="Amount (₹)",
                title="Expense Mix (All Processed Months)",
                hole=0.45,
                template="plotly_white",
            )
            fig2.update_layout(margin=dict(l=20, r=20, t=45, b=20))
            st.plotly_chart(fig2, use_container_width=True)

    cash_df: pd.DataFrame = data["cash_df"]
    if not cash_df.empty:
        cash_df["cum_rupees"] = cash_df["net_paise"].cumsum() / 100.0
        fig3 = px.line(
            cash_df,
            x="entry_date",
            y="cum_rupees",
            title="Cumulative Cash & Bank Balance Trend (₹)",
            color_discrete_sequence=["#13A89E"],
            template="plotly_white",
        )
        fig3.update_layout(margin=dict(l=20, r=20, t=45, b=20), yaxis_title="Balance (₹)", xaxis_title="Date")
        st.plotly_chart(fig3, use_container_width=True)

except Exception as exc:
    st.error(f"Could not load Command Center: {exc}")
