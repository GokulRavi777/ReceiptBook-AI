"""Page 12: Business Case — Interactive SaaS unit economics, break-even, and sensitivity."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from app.ui_helpers import render_header
from core.businesscase import compute_business_case

st.set_page_config(page_title="Business Case | ReceiptBooks AI", layout="wide")

render_header(
    "12 · Business Case",
    "Interactive SaaS unit economics, break-even user count, 12-month projections, and sensitivity analysis.",
    "Default assumptions: Starter ₹299/mo, variable cost ₹60/user, fixed cost ₹20,000/mo (~84 Starter users to break even).",
)

c1, c2, c3, c4 = st.columns(4)
starter_p = c1.number_input("Starter Price (₹/mo)", min_value=99, value=299, step=50)
pro_p = c2.number_input("Pro Price (₹/mo)", min_value=199, value=799, step=50)
pro_mix = c3.slider("Pro Tier Mix (%)", 0, 100, 25, 5)
var_cost = c4.number_input("Variable Cost (₹/user/mo)", min_value=10, value=60, step=10)

c5, c6, c7, c8 = st.columns(4)
fixed_cost = c5.number_input("Fixed Costs (₹/mo)", min_value=1000, value=20000, step=2000)
cac = c6.number_input("CAC (₹/user)", min_value=0, value=600, step=100)
churn = c7.slider("Monthly Churn (%)", 0.0, 20.0, 4.0, 0.5)
new_users = c8.number_input("Base New Users/mo", min_value=1, value=18, step=2)

bc = compute_business_case(
    starter_price_inr=float(starter_p),
    pro_price_inr=float(pro_p),
    pro_mix_pct=float(pro_mix),
    variable_cost_inr=float(var_cost),
    fixed_cost_monthly_inr=float(fixed_cost),
    cac_inr=float(cac),
    monthly_churn_pct=float(churn),
    monthly_new_users_base=int(new_users),
)

m1, m2, m3, m4 = st.columns(4)
m1.metric("Blended ARPU", f"₹{bc['blended_arpu_inr']:,.2f}")
m2.metric("Contribution Margin", f"₹{bc['contribution_margin_inr']:,.2f}")
m3.metric("Break-Even Users (Starter / Blended)", f"{bc['breakeven_users_starter']} / {bc['breakeven_users_blended']}")
m4.metric("CAC Payback Period", f"{bc['payback_months']} months")

# 12-month projection chart across 3 scenarios
proj_rows = []
for scen_name, rows in bc["scenarios"].items():
    for r in rows:
        proj_rows.append({"Scenario": scen_name, "Month": r["month"], "Net Profit (₹)": r["net_profit_inr"], "Users": r["users"]})

fig = px.line(
    pd.DataFrame(proj_rows),
    x="Month",
    y="Net Profit (₹)",
    color="Scenario",
    markers=True,
    title="12-Month Monthly Net Profit Projection (3 Scenarios)",
    color_discrete_map={"Conservative": "#D9383A", "Base": "#0B2545", "Optimistic": "#13A89E"},
    template="plotly_white",
)
st.plotly_chart(fig, use_container_width=True)

st.subheader("Price vs Variable Cost Break-Even Sensitivity (Users)")
st.dataframe(pd.DataFrame(bc["sensitivity"]), use_container_width=True, hide_index=True)
