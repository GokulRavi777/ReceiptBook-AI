"""Page 08: Forecast and What-If — 90-day SARIMAX/ES forecast, backtest, and scenario builder."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.ui_helpers import current_db_version, get_ui_conn, render_header
from core.db import get_connection
from core.forecast import run_forecast, run_what_if
from core.money import format_inr

st.set_page_config(page_title="Forecast & What-If | ReceiptBooks AI", layout="wide")

render_header(
    "08 · Forecast and What-If",
    "90-day cash balance forecast with 80%/95% intervals, 30-day backtest, and interactive what-if simulator.",
    "Fits `SARIMAX(1,0,1)(1,1,1,7)` on daily net cash flows (accounts 1000+1010) with automatic fallback to `ExponentialSmoothing(seasonal=7)`.",
)

if "saved_scenarios" not in st.session_state:
    st.session_state["saved_scenarios"] = []


@st.cache_data
def _cached_forecast(db_version: int):
    conn = get_connection(read_only=True)
    try:
        return run_forecast(conn, horizon_days=90)
    finally:
        conn.close()


try:
    fc = _cached_forecast(current_db_version())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Model Used", fc["model_used"])
    c2.metric("Current Cash", format_inr(fc["ending_cash_paise"]))
    c3.metric("Model 30d sMAPE / Naive", f"{fc['backtest']['model_smape']}% / {fc['backtest']['naive_smape']}%")
    c4.metric(
        "MIN_CASH Breach",
        fc["first_breach_date"] or "No breach in 90d",
    )

    if fc["first_breach_date"]:
        st.warning(f"Projected cash falls below MIN_CASH ({format_inr(fc['min_cash_paise'])}) on {fc['first_breach_date']}.")

    st.subheader("What-If Scenario Simulator")
    wc1, wc2, wc3, wc4, wc5 = st.columns(5)
    price_chg = wc1.slider("Price Change (%)", -20, 20, 0, 1)
    sup_delay = wc2.slider("Supplier Delay (days)", 0, 30, 0, 1)
    new_fixed = wc3.number_input("New Monthly Fixed Cost (₹)", min_value=0, value=0, step=1000)
    rent_chg = wc4.number_input("Rent Change (₹/mo)", value=0, step=1000)
    capex = wc5.number_input("One-Time Capex (₹)", min_value=0, value=0, step=5000)

    conn = get_ui_conn()
    wi = run_what_if(
        conn,
        fc,
        price_change_pct=float(price_chg),
        supplier_delay_days=int(sup_delay),
        new_monthly_fixed_cost_paise=int(new_fixed * 100),
        rent_change_paise=int(rent_chg * 100),
        one_time_capex_paise=int(capex * 100),
    )
    conn.close()

    # Plot Base (with 80/95 bands) vs Scenario
    fig = go.Figure()
    dates = fc["dates"]
    fig.add_trace(go.Scatter(x=dates, y=[v / 100 for v in fc["balance_upper_95_paise"]], line=dict(width=0), showlegend=False))
    fig.add_trace(go.Scatter(x=dates, y=[v / 100 for v in fc["balance_lower_95_paise"]], fill="tonexty", fillcolor="rgba(19,168,158,0.12)", line=dict(width=0), name="95% CI"))
    fig.add_trace(go.Scatter(x=dates, y=[v / 100 for v in fc["balance_mean_paise"]], line=dict(color="#0B2545", width=2.5), name="Base Forecast"))
    fig.add_trace(go.Scatter(x=dates, y=[v / 100 for v in wi["scenario_balance_paise"]], line=dict(color="#13A89E", width=2.5, dash="dash"), name="What-If Scenario"))
    fig.add_hline(y=fc["min_cash_paise"] / 100, line_dash="dot", line_color="red", annotation_text="MIN_CASH")
    fig.update_layout(title="90-Day Cash Balance Projection: Base vs What-If (₹)", yaxis_title="Balance (₹)", template="plotly_white")
    st.plotly_chart(fig, use_container_width=True)

    # Delta table
    delta_df = pd.DataFrame(
        [
            {"Metric": "Day 30 Cash", "Base": format_inr(wi["base_metrics"]["day_30"]), "Scenario": format_inr(wi["scenario_metrics"]["day_30"]), "Delta": format_inr(wi["delta"]["day_30"])},
            {"Metric": "Day 60 Cash", "Base": format_inr(wi["base_metrics"]["day_60"]), "Scenario": format_inr(wi["scenario_metrics"]["day_60"]), "Delta": format_inr(wi["delta"]["day_60"])},
            {"Metric": "Day 90 Cash", "Base": format_inr(wi["base_metrics"]["day_90"]), "Scenario": format_inr(wi["scenario_metrics"]["day_90"]), "Delta": format_inr(wi["delta"]["day_90"])},
            {"Metric": "Min Cash Balance", "Base": format_inr(wi["base_metrics"]["min_balance"]), "Scenario": format_inr(wi["scenario_metrics"]["min_balance"]), "Delta": format_inr(wi["delta"]["min_balance"])},
            {"Metric": "Monthly Profit Delta", "Base": "—", "Scenario": "—", "Delta": format_inr(wi["delta"]["monthly_profit_delta"])},
        ]
    )
    st.dataframe(delta_df, use_container_width=True, hide_index=True)

    # Save up to 5 named scenarios
    sc_col1, sc_col2 = st.columns([3, 1])
    sc_name = sc_col1.text_input("Scenario Name", value=f"Scenario {len(st.session_state['saved_scenarios']) + 1}")
    if sc_col2.button("Save Scenario (max 5)"):
        if len(st.session_state["saved_scenarios"]) >= 5:
            st.warning("Maximum 5 saved scenarios reached.")
        else:
            st.session_state["saved_scenarios"].append(
                {
                    "Name": sc_name,
                    "Price %": price_chg,
                    "Delay (d)": sup_delay,
                    "Day 30": format_inr(wi["scenario_metrics"]["day_30"]),
                    "Day 90": format_inr(wi["scenario_metrics"]["day_90"]),
                    "Min Bal": format_inr(wi["scenario_metrics"]["min_balance"]),
                }
            )

    if st.session_state["saved_scenarios"]:
        st.subheader("Saved Scenarios Comparison")
        st.dataframe(pd.DataFrame(st.session_state["saved_scenarios"]), use_container_width=True, hide_index=True)

except Exception as exc:
    st.error(f"Error in Forecast: {exc}")
