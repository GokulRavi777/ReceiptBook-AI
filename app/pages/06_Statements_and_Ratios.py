"""Page 06: Statements and Ratios — P&L, Balance Sheet, Cash Flow, Ratios, Excel export."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.money import format_inr
from core.statements import (
    balance_sheet,
    cash_flow_statement,
    export_statements_excel,
    financial_ratios,
    income_statement,
)

st.set_page_config(page_title="Statements & Ratios | ReceiptBooks AI", layout="wide")

render_header(
    "06 · Statements and Ratios",
    "Income Statement, Balance Sheet (with accounting equation check), Direct Cash Flow, Financial Ratios, and Excel Export.",
    "All statements are computed directly from integer-paise ledger lines. Fixed vs Variable cost classification powers the break-even sales calculation.",
)

try:
    conn = get_ui_conn()
    c1, c2, c3 = st.columns(3)
    d_from = c1.text_input("From Date", value="2025-12-01")
    d_to = c2.text_input("To Date / As Of", value="2026-10-31")
    prior_from = c3.text_input("Prior From (optional)", value="2025-12-01")

    pnl = income_statement(conn, d_from, d_to)
    bs = balance_sheet(conn, d_to)
    cf = cash_flow_statement(conn, d_from, d_to)
    rat = financial_ratios(conn, d_from, d_to, d_to)

    xlsx_bytes = export_statements_excel(conn, d_from, d_to, d_to)
    st.download_button(
        "Download All Statements (Excel .xlsx)",
        data=xlsx_bytes,
        file_name=f"Financial_Statements_{d_from}_to_{d_to}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )

    t_pnl, t_bs, t_cf, t_rat = st.tabs(["Income Statement (P&L)", "Balance Sheet", "Cash Flow (Direct)", "Ratios & Break-Even"])

    with t_pnl:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Revenue", format_inr(pnl["total_revenue_paise"]))
        m2.metric("Gross Profit", format_inr(pnl["gross_profit_paise"]))
        m3.metric("Total Expenses", format_inr(pnl["total_expenses_paise"]))
        m4.metric("Net Profit", format_inr(pnl["net_profit_paise"]))

        rows = [
            {"Code": r["code"], "Account": r["name"], "Type": r["type"], "Amount": format_inr(r["net_paise"])}
            for r in pnl["revenues"] + pnl["expenses"]
        ]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with t_bs:
        if bs["balanced"]:
            st.success(
                f"Accounting Equation Balanced: Assets ({format_inr(bs['total_assets_paise'])}) = "
                f"Liabilities ({format_inr(bs['total_liabilities_paise'])}) + Equity ({format_inr(bs['total_equity_paise'])})"
            )
        else:
            st.error(f"Balance Sheet Imbalance: {format_inr(bs['difference_paise'])}")

        bc1, bc2, bc3 = st.columns(3)
        with bc1:
            st.markdown("**Assets**")
            st.dataframe(
                pd.DataFrame([{"Account": a["name"], "Balance": format_inr(a["balance_paise"])} for a in bs["assets"]]),
                use_container_width=True,
                hide_index=True,
            )
        with bc2:
            st.markdown("**Liabilities**")
            st.dataframe(
                pd.DataFrame([{"Account": l["name"], "Balance": format_inr(l["balance_paise"])} for l in bs["liabilities"]]),
                use_container_width=True,
                hide_index=True,
            )
        with bc3:
            st.markdown("**Equity**")
            st.dataframe(
                pd.DataFrame([{"Account": e["name"], "Balance": format_inr(e["balance_paise"])} for e in bs["equity"]]),
                use_container_width=True,
                hide_index=True,
            )

    with t_cf:
        cf_rows = [
            ("Operating Cash Flow", format_inr(cf["operating_paise"])),
            ("Investing Cash Flow", format_inr(cf["investing_paise"])),
            ("Financing Cash Flow", format_inr(cf["financing_paise"])),
            ("Net Change in Cash", format_inr(cf["net_change_paise"])),
            ("Beginning Cash & Bank", format_inr(cf["beginning_cash_paise"])),
            ("Ending Cash & Bank", format_inr(cf["ending_cash_paise"])),
        ]
        st.table(pd.DataFrame(cf_rows, columns=["Cash Flow Section", "Amount"]))

    with t_rat:
        r1, r2, r3, r4 = st.columns(4)
        r1.metric("Gross Margin", f"{rat['gross_margin_pct']}%")
        r2.metric("Net Margin", f"{rat['net_margin_pct']}%")
        r3.metric("Break-Even Sales", format_inr(rat["break_even_sales_paise"]))
        r4.metric("Current Ratio", f"{rat['current_ratio']}" if rat["current_ratio"] is not None else "N/A (0 CL)")

        st.subheader("Fixed vs Variable Cost Classification")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Code": c["code"],
                        "Account": c["name"],
                        "Classification": c["classification"],
                        "Amount": format_inr(c["amount_paise"]),
                        "% of Revenue": f"{c['pct_of_revenue']}%",
                    }
                    for c in rat["cost_classification_table"]
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )

    conn.close()
except Exception as exc:
    st.error(f"Error loading Statements: {exc}")
