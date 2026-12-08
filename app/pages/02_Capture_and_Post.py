"""Page 02: Capture and Post — Bank CSV, Owner Messages, P2 Receipts, Error-Rate Slider."""

from __future__ import annotations

import io
import json
import pandas as pd
import streamlit as st

from app.ui_helpers import get_ui_conn, render_header
from core.db import ROOT_DIR
from core.ingest import extract_receipt_item, import_bank_csv, load_messages_jsonl
from core.money import format_inr
from core.pipeline import process
from core.providers.mock import MockProvider

st.set_page_config(page_title="Capture and Post | ReceiptBooks AI", layout="wide")

render_header(
    "02 · Capture and Post",
    "Ingest bank statements, plain-language messages, or receipts and route them through AI + Rules Engine.",
    "The AI provider proposes a balanced `JournalProposal`. The deterministic rules engine (V1–V9) decides `AUTO_POST`, `QUEUED`, or `REJECTED` (retried once before queueing with errors).",
)

with st.expander("🛡️ Guardrail Stress Test (Optional Fault Injection)", expanded=False):
    error_rate_pct = st.slider(
        "Fault Injection Rate (%)",
        min_value=0,
        max_value=50,
        value=0,
        step=5,
        help="Injects synthetic accounting faults (unbalanced lines, invalid account codes, wrong side, future dates) to verify rules-engine protection.",
    )
error_rate = error_rate_pct / 100.0


def _render_results(res: dict) -> None:
    cnt = res["counts"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Processed", cnt["total"])
    c2.metric("AUTO_POSTED", cnt["auto_posted"])
    c3.metric("QUEUED", cnt["queued"])
    c4.metric("REJECTED (Caught)", cnt["rejected"])
    st.caption(f"Processed in {res['elapsed_ms']} ms")

    rows = []
    for d in res["decisions"]:
        amt = sum(l["debit_paise"] for l in d["proposal"]["lines"])
        rows.append(
            {
                "Date": d["date"],
                "Source": d["source"],
                "Narration": d["narration"],
                "Amount": format_inr(amt),
                "Confidence": d["confidence"],
                "Decision": d["decision"],
                "Entry/Queue ID": d["entry_id"] or f"Q#{d['queue_id']}",
            }
        )
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True)

    with st.expander("Expandable Per-Item Rule Results (first 25 items)"):
        for d in res["decisions"][:25]:
            st.markdown(f"**[{d['decision']}]** `{d['date']}` — {d['narration']} (conf: {d['confidence']})")
            for r in d["results"]:
                icon = "✅" if r["passed"] else ("🛑" if r["severity"] == "BLOCK" else "⚠️")
                st.caption(f"{icon} **{r['rule']}** ({r['severity']}): {r['message']}")


tab1, tab2, tab3 = st.tabs(["Bank Statement CSV", "Owner Message Box", "Receipt Image (P2)"])

with tab1:
    st.markdown("Upload a bank statement CSV (`date, narration, debit, credit, balance`) or load the raw **November 2026** sample.")
    uploaded = st.file_uploader("Upload Bank CSV", type=["csv"])
    col_a, col_b = st.columns(2)
    load_nov = col_a.button("Load & Process Raw November 2026 Bank Statement", type="primary")
    reprocess_sample = col_b.button("Reprocess 15-Item Sample with Current Error-Rate Slider")

    if uploaded is not None and st.button("Process Uploaded CSV"):
        try:
            conn = get_ui_conn()
            text_io = io.StringIO(uploaded.getvalue().decode("utf-8"))
            imp = import_bank_csv(conn, text_io)
            res = process(conn, imp["items"], provider=MockProvider(error_rate=error_rate))
            conn.close()
            _render_results(res)
        except Exception as exc:
            st.error(f"Failed to process CSV: {exc}")

    if load_nov:
        try:
            conn = get_ui_conn()
            nov_path = ROOT_DIR / "data" / "mock" / "november_bank_statement.csv"
            imp = import_bank_csv(conn, nov_path)
            if imp["imported_count"] == 0:
                st.warning("November bank lines were already imported (deduped by import_hash). Use 'Reprocess 15-Item Sample' or Reset Demo in Settings.")
            else:
                res = process(conn, imp["items"], provider=MockProvider(error_rate=error_rate))
                _render_results(res)
            conn.close()
        except Exception as exc:
            st.error(f"Error loading November bank statement: {exc}")

    if reprocess_sample:
        try:
            conn = get_ui_conn()
            nov_path = ROOT_DIR / "data" / "mock" / "november_bank_statement.csv"
            df_nov = pd.read_csv(nov_path).head(15)
            sample_items = []
            for idx, r in df_nov.iterrows():
                sample_items.append(
                    {
                        "source": "BANK",
                        "source_ref": f"SAMPLE-{idx}-{error_rate_pct}",
                        "date": str(r["date"]),
                        "narration": str(r["narration"]),
                        "debit_paise": int(round(float(r["debit"]) * 100)),
                        "credit_paise": int(round(float(r["credit"]) * 100)),
                    }
                )
            res = process(conn, sample_items, provider=MockProvider(error_rate=error_rate))
            conn.close()
            _render_results(res)
        except Exception as exc:
            st.error(f"Error reprocessing sample: {exc}")

with tab2:
    sample_msgs = [
        "paid ramesh 500 cash for transport",
        "bought milk 340 cash",
        "received 12000 from zenith for invoice",
        "UPI/DR/661209331/GANESH TRADERS/PYTM 4800",
        "paal vangi 420 cash",
    ]
    chosen = st.selectbox("Sample messages", ["(Custom)"] + sample_msgs)
    msg_date = st.text_input("Date (YYYY-MM-DD)", value="2026-11-15")
    msg_text = st.text_area("Message text", value="" if chosen == "(Custom)" else chosen)

    c_m1, c_m2 = st.columns(2)
    if c_m1.button("Process Single Message", type="primary"):
        if not msg_text.strip():
            st.warning("Enter a message first.")
        else:
            try:
                conn = get_ui_conn()
                res = process(
                    conn,
                    [{"source": "MESSAGE", "source_ref": f"UI-MSG-{msg_date}-{hash(msg_text)}", "date": msg_date, "text": msg_text}],
                    provider=MockProvider(error_rate=error_rate),
                )
                conn.close()
                _render_results(res)
            except Exception as exc:
                st.error(f"Error processing message: {exc}")

    if c_m2.button("Load & Process November Owner Messages"):
        try:
            conn = get_ui_conn()
            items = load_messages_jsonl(ROOT_DIR / "data" / "mock" / "november_messages.jsonl")
            res = process(conn, items, provider=MockProvider(error_rate=error_rate))
            conn.close()
            _render_results(res)
        except Exception as exc:
            st.error(f"Error processing November messages: {exc}")

with tab3:
    st.markdown("Scan a receipt image or select a sample vendor receipt to extract line items and GST.")
    receipts_dir = ROOT_DIR / "data" / "mock" / "receipts"
    available = sorted([p.name for p in receipts_dir.glob("*.png")]) if receipts_dir.exists() else []
    sel_rec = st.selectbox("Select Receipt", available)
    if sel_rec and (receipts_dir / sel_rec).exists():
        st.image(str(receipts_dir / sel_rec), width=320, caption=f"Receipt: {sel_rec}")
        if st.button("Extract & Process Selected Receipt"):
            try:
                conn = get_ui_conn()
                item = extract_receipt_item(sel_rec, receipts_dir=receipts_dir)
                res = process(conn, [item], provider=MockProvider(error_rate=error_rate))
                conn.close()
                _render_results(res)
            except Exception as exc:
                st.error(f"Receipt processing failed: {exc}")
