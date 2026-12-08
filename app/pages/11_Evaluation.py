"""Page 11: Evaluation — Ablation, error-rate sweep, and 30-question Ask Your Books accuracy."""

from __future__ import annotations

import json
import pandas as pd
import plotly.express as px
import streamlit as st

from app.ui_helpers import render_header
from core.db import get_db_path
from eval.run_eval import RESULTS_DIR, run_full_evaluation

st.set_page_config(page_title="Evaluation | ReceiptBooks AI", layout="wide")

render_header(
    "11 · Evaluation & Benchmarks",
    "Quantitative ablation (RULES_ONLY vs LLM_ONLY vs HYBRID), guardrail stress sweep, and Ask Your Books 30-Q benchmark.",
    "Evaluates posting correctness, ledger error rate, review burden, anomaly F1, forecast backtest, and 30-question pandas-verified QA accuracy.",
)

report_path = RESULTS_DIR / "eval_report.json"

if st.button("Run Benchmark Suite", type="primary"):
    with st.spinner("Running ablation, stress sweep (0%, 5%, 10%, 20%), and 30-Q benchmark..."):
        report = run_full_evaluation(get_db_path())
    st.success("Benchmarks complete! Updated eval_report.json and eval_report.md.")
else:
    if report_path.exists():
        report = json.loads(report_path.read_text(encoding="utf-8"))
    else:
        report = None

if report is None:
    st.info("No benchmark report generated yet. Click **Run Benchmark Suite** above.")
else:
    st.subheader("1. Architecture Ablation (10% Fault Rate)")
    st.dataframe(pd.DataFrame(report["ablation"]), use_container_width=True, hide_index=True)

    st.subheader("2. Guardrail Stress Sweep: 0% Ledger Error Rate")
    sweep_df = pd.DataFrame(report["error_rate_sweep"])
    sweep_df["Error Rate (%)"] = (sweep_df["error_rate"] * 100).astype(int)
    fig = px.line(
        sweep_df,
        x="Error Rate (%)",
        y="ledger_error_rate_pct",
        color="mode",
        markers=True,
        title="Ledger Error Rate vs Fault Injection Rate (%)",
        labels={"ledger_error_rate_pct": "Invalid Entries Reaching Ledger (%)"},
        color_discrete_map={"LLM_ONLY": "#D9383A", "HYBRID": "#13A89E"},
        template="plotly_white",
    )
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("3. Downstream Analytics & Month-Close Speedup")
    c1, c2, c3, c4 = st.columns(4)
    qa = report["ask_books_qa"]
    c1.metric("Ask Your Books (30-Q)", f"{qa['correct']}/{qa['total_questions']} ({qa['accuracy_pct']}%)")
    c2.metric("Citation Traceability", f"{qa['traceability_pct']}%")
    c3.metric("Forecast 30d sMAPE", f"{report['forecast_backtest']['model_smape']}%")
    c4.metric("Month-Close Speedup", f"{report['month_close_time']['speedup_factor']}x faster")
