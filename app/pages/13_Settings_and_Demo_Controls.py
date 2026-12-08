"""Page 13: Settings and Demo Controls — Provider, thresholds, GST rates, reseed & reset."""

from __future__ import annotations

import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.db import bump_db_version, get_db_path, get_setting, set_setting
from core.seed import seed_database

st.set_page_config(page_title="Workspace Settings | ReceiptBooks AI", layout="wide")

render_header(
    "13 · Workspace Settings",
    "Configure AI engine, confidence threshold, GST rates, minimum cash buffer, or reset workspace data.",
    "Changes are persisted in the SQLite `settings` table and increment `DB_VERSION` to invalidate UI caches.",
)

try:
    conn = get_ui_conn()
    cur_biz = get_setting(conn, "BUSINESS_NAME", "Brew & Bites Café, Chennai") or "Brew & Bites Café, Chennai"
    cur_provider = get_setting(conn, "LLM_PROVIDER", "mock") or "mock"
    cur_thresh = float(get_setting(conn, "CONFIDENCE_THRESHOLD", "0.80") or "0.80")
    cur_min_cash = int(get_setting(conn, "MIN_CASH_PAISE", "5000000") or "5000000")
    cur_gst_sales = float(get_setting(conn, "GST_SALES_RATE", "0.05") or "0.05")
    cur_gst_raw = float(get_setting(conn, "GST_RAW_RATE", "0.05") or "0.05")
    cur_gst_std = float(get_setting(conn, "GST_STD_RATE", "0.18") or "0.18")

    with st.form("settings_form"):
        new_biz = st.text_input("Workspace / Business Name", value=cur_biz)
        c1, c2 = st.columns(2)
        new_prov = c1.selectbox("LLM Provider", ["mock", "gemini", "anthropic"], index=["mock", "gemini", "anthropic"].index(cur_provider) if cur_provider in ("mock", "gemini", "anthropic") else 0)
        new_thresh = c2.slider("Confidence Threshold (V8)", 0.50, 0.99, cur_thresh, 0.05)

        c3, c4 = st.columns(2)
        new_min_cash_inr = c3.number_input("MIN_CASH Alert Threshold (₹)", min_value=0, value=cur_min_cash // 100, step=5000)
        new_gst_sales = c4.number_input("GST Sales Rate", min_value=0.0, max_value=0.28, value=cur_gst_sales, step=0.01)

        c5, c6 = st.columns(2)
        new_gst_raw = c5.number_input("GST Raw Materials Rate", min_value=0.0, max_value=0.28, value=cur_gst_raw, step=0.01)
        new_gst_std = c6.number_input("GST Standard Services Rate", min_value=0.0, max_value=0.28, value=cur_gst_std, step=0.01)

        if st.form_submit_button("Save Settings", type="primary"):
            set_setting(conn, "BUSINESS_NAME", new_biz.strip() or "Small Business Workspace")
            set_setting(conn, "LLM_PROVIDER", new_prov)
            set_setting(conn, "CONFIDENCE_THRESHOLD", f"{new_thresh:.2f}")
            set_setting(conn, "MIN_CASH_PAISE", str(int(new_min_cash_inr * 100)))
            set_setting(conn, "GST_SALES_RATE", f"{new_gst_sales:.2f}")
            set_setting(conn, "GST_RAW_RATE", f"{new_gst_raw:.2f}")
            set_setting(conn, "GST_STD_RATE", f"{new_gst_std:.2f}")
            bump_db_version(conn)
            conn.commit()
            st.success("Settings saved!")
            st.rerun()

    conn.close()

    st.divider()
    st.subheader("Workspace Reset")
    st.caption("Restores the workspace database to the initial baseline (Dec 2025 – Oct 2026 processed, November 2026 pending).")
    if st.button("Reset & Re-initialize Workspace", type="secondary"):
        with st.spinner("Resetting workspace database..."):
            res = seed_database(get_db_path(), reset=True)
        st.success(f"Workspace reset complete! {res}")
        st.rerun()

except Exception as exc:
    st.error(f"Error in Settings: {exc}")
