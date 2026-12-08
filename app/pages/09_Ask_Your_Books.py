"""Page 09: Ask Your Books — Natural language chat interface with SQL guardrails."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.askbooks import SUGGESTION_CHIPS, ask_books
from core.db import get_db_path

st.set_page_config(page_title="Ask Your Books | ReceiptBooks AI", layout="wide")

render_header(
    "09 · Ask Your Books",
    "Ask questions about your ledger, P&L, cash, GST, and budgets in plain English with cited entry IDs.",
    "Executes generated SQL on a read-only SQLite connection (`mode=ro`) with `sqlite3.set_authorizer` allowing ONLY `SELECT` on 4 allowlisted views (`v_ledger`, `v_monthly_pnl`, `v_bank_lines`, `v_budget_vs_actual`), `LIMIT 200`, and a 2-second timeout.",
)

show_sql = st.toggle("Show generated SQL", value=True)

st.markdown("**Try a question:**")
chip_cols = st.columns(4)
clicked_q = None
for idx, chip in enumerate(SUGGESTION_CHIPS):
    if chip_cols[idx % 4].button(chip, key=f"chip_{idx}"):
        clicked_q = chip

user_q = st.chat_input("Ask a question about your books (e.g. 'Why did profit change in 2026-10?')")
question = clicked_q or user_q

if "ask_history" not in st.session_state:
    st.session_state["ask_history"] = []

if question:
    try:
        conn = get_ui_conn()
        res = ask_books(conn, question, db_path=get_db_path())
        conn.close()
        st.session_state["ask_history"].append(res)
    except Exception as exc:
        st.error(f"Query failed: {exc}")

for item in reversed(st.session_state["ask_history"]):
    with st.chat_message("user"):
        st.write(item["question"])
    with st.chat_message("assistant"):
        if item["refused"]:
            st.warning(item["answer"])
        else:
            st.markdown(item["answer"])
            if item["cited_entry_ids"]:
                st.caption(f"Cited Ledger Entry IDs: {', '.join(f'#{i}' for i in item['cited_entry_ids'])}")
            if show_sql:
                st.code(item["sql"], language="sql")
            if item["rows"]:
                st.dataframe(pd.DataFrame(item["rows"]), use_container_width=True, hide_index=True)
