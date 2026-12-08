"""Page 07: Insights — Anomalies, Budget vs Actual, and Guarded CFO Commentary."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.anomaly import detect_anomalies
from core.money import format_inr
from core.variance import analyze_variance

st.set_page_config(page_title="Insights | ReceiptBooks AI", layout="wide")

render_header(
    "07 · Insights",
    "Expense anomaly detection (IsolationForest + IQR + duplicates), monthly budget variance, and CFO commentary.",
    "Anomalies use log-amount, within-category z-score, day-of-week, and counterparty frequency. CFO commentary enforces a numeric consistency guard against computed figures.",
)

try:
    conn = get_ui_conn()
    tab_anom, tab_var = st.tabs(["Anomaly Detection", "Budget vs Actual & CFO Commentary"])

    with tab_anom:
        anom = detect_anomalies(conn)
        c1, c2 = st.columns(2)
        c1.metric("Total Expense Entries Analyzed", anom["summary"]["total_expenses"])
        c2.metric("Flagged Anomalies", anom["summary"]["flagged_count"])

        if anom["all_points"]:
            df_pts = pd.DataFrame(anom["all_points"])
            fig = px.scatter(
                df_pts,
                x="entry_date",
                y="amount_rupees",
                color="flagged",
                hover_data=["account_name", "narration", "reasons"],
                title="Expense Distribution & Flagged Anomalies (₹)",
                color_discrete_map={False: "#13A89E", True: "#D9383A"},
                template="plotly_white",
            )
            st.plotly_chart(fig, use_container_width=True)

        if anom["flagged"]:
            st.subheader("Flagged Expense Items")
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Entry ID": f["entry_id"],
                            "Date": f["entry_date"],
                            "Category": f["account_name"],
                            "Narration": f["narration"],
                            "Amount": format_inr(f["amount_paise"]),
                            "Severity": f["severity"],
                            "Reasons": f["reasons"],
                        }
                        for f in anom["flagged"]
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )

    with tab_var:
        months = ["2026-10", "2026-09", "2026-08", "2026-07", "2026-06", "2026-05", "2026-04", "2026-03", "2026-02", "2026-01", "2025-12", "2026-11"]
        sel_m = st.selectbox("Select Month", months)
        var_res = analyze_variance(conn, sel_m)

        st.info(f"**CFO Commentary ({var_res['commentary_source']}):** {var_res['commentary']}")

        st.markdown("**Recommended Actions:**")
        for idx, act in enumerate(var_res["recommended_actions"], 1):
            st.markdown(f"{idx}. {act}")

        if var_res["variances"]:
            df_v = pd.DataFrame(
                [
                    {
                        "Code": v["account_code"],
                        "Category": v["account_name"],
                        "Budget": format_inr(v["budget_paise"]),
                        "Actual": format_inr(v["actual_paise"]),
                        "Variance": format_inr(v["variance_paise"]),
                        "Variance %": f"{v['variance_pct']:+.1f}%",
                        "Flag (>10%)": "⚠️" if v["flagged"] else "OK",
                    }
                    for v in var_res["variances"]
                ]
            )
            st.dataframe(df_v, use_container_width=True, hide_index=True)

    conn.close()
except Exception as exc:
    st.error(f"Error loading Insights: {exc}")
