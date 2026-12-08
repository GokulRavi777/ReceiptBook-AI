"""Build 30 Ask Your Books benchmark questions with ground-truth values computed via pandas."""

from __future__ import annotations

import sqlite3
from typing import Any, Dict, List

import pandas as pd


def build_qa_benchmark(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Compute 30 questions and expected numeric answers independently using pandas."""
    df_ledger = pd.read_sql_query("SELECT * FROM v_ledger", conn)
    df_pnl = pd.read_sql_query("SELECT * FROM v_monthly_pnl", conn)
    df_bva = pd.read_sql_query("SELECT * FROM v_budget_vs_actual", conn)
    df_bank = pd.read_sql_query("SELECT * FROM v_bank_lines", conn)

    def _cat_spend(code: str, month: str | None = None) -> int:
        sub = df_ledger[df_ledger["account_code"] == code]
        if month:
            sub = sub[sub["entry_date"].str.startswith(month)]
        return int((sub["debit_paise"] - sub["credit_paise"]).sum())

    def _rev(month: str | None = None) -> int:
        sub = df_pnl[df_pnl["account_type"] == "Income"]
        if month:
            sub = sub[sub["month"] == month]
        return int(sub["net_credit_paise"].sum())

    def _exp(month: str | None = None) -> int:
        sub = df_pnl[df_pnl["account_type"] == "Expense"]
        if month:
            sub = sub[sub["month"] == month]
        return int(sub["net_debit_paise"].sum())

    def _profit(month: str | None = None) -> int:
        return _rev(month) - _exp(month)

    cash_bal = int(
        df_ledger[df_ledger["account_code"].isin(["1000", "1010"])]
        .eval("debit_paise - credit_paise")
        .sum()
    )
    bank_bal = int(
        df_ledger[df_ledger["account_code"] == "1010"]
        .eval("debit_paise - credit_paise")
        .sum()
    )
    cash_hand = int(
        df_ledger[df_ledger["account_code"] == "1000"]
        .eval("debit_paise - credit_paise")
        .sum()
    )
    gst_out = int(df_ledger[df_ledger["account_code"] == "2100"].eval("credit_paise - debit_paise").sum())
    gst_in = int(df_ledger[df_ledger["account_code"] == "1100"].eval("debit_paise - credit_paise").sum())
    gst_net = gst_out - gst_in

    largest_exp_row = df_ledger[(df_ledger["account_type"] == "Expense") & (df_ledger["debit_paise"] > 0)].sort_values(
        "debit_paise", ascending=False
    )
    largest_exp = int(largest_exp_row.iloc[0]["debit_paise"]) if not largest_exp_row.empty else 0

    questions: List[Dict[str, Any]] = [
        {"id": 1, "question": "What is our cash balance now?", "expected": cash_bal},
        {"id": 2, "question": "What is our bank balance now?", "expected": bank_bal},
        {"id": 3, "question": "What is our cash in hand?", "expected": cash_hand},
        {"id": 4, "question": "What is total revenue in 2026-10?", "expected": _rev("2026-10")},
        {"id": 5, "question": "What is total revenue in 2026-09?", "expected": _rev("2026-09")},
        {"id": 6, "question": "What is total revenue in 2026-08?", "expected": _rev("2026-08")},
        {"id": 7, "question": "What is total revenue?", "expected": _rev()},
        {"id": 8, "question": "What are total expenses in 2026-10?", "expected": _exp("2026-10")},
        {"id": 9, "question": "What are total expenses in 2026-09?", "expected": _exp("2026-09")},
        {"id": 10, "question": "What are total expenses?", "expected": _exp()},
        {"id": 11, "question": "What is net profit in 2026-10?", "expected": _profit("2026-10")},
        {"id": 12, "question": "What is net profit in 2026-09?", "expected": _profit("2026-09")},
        {"id": 13, "question": "What is net profit in 2026-01?", "expected": _profit("2026-01")},
        {"id": 14, "question": "What is net profit?", "expected": _profit()},
        {"id": 15, "question": "Total spend on Raw Materials in 2026-10", "expected": _cat_spend("5000", "2026-10")},
        {"id": 16, "question": "Total spend on Raw Materials in 2026-09", "expected": _cat_spend("5000", "2026-09")},
        {"id": 17, "question": "Total spend on Rent in 2026-10", "expected": _cat_spend("5100", "2026-10")},
        {"id": 18, "question": "Total spend on Rent", "expected": _cat_spend("5100")},
        {"id": 19, "question": "Total spend on Utilities in 2026-10", "expected": _cat_spend("5200", "2026-10")},
        {"id": 20, "question": "Total spend on Salaries in 2026-10", "expected": _cat_spend("5500", "2026-10")},
        {"id": 21, "question": "Total spend on Salaries", "expected": _cat_spend("5500")},
        {"id": 22, "question": "Total spend on Marketing in 2026-10", "expected": _cat_spend("5600", "2026-10")},
        {"id": 23, "question": "Total spend on Repairs in 2026-10", "expected": _cat_spend("5700", "2026-10")},
        {"id": 24, "question": "Total spend on Travel and Transport in 2026-10", "expected": _cat_spend("5300", "2026-10")},
        {"id": 25, "question": "Total spend on Supplies in 2026-10", "expected": _cat_spend("5400", "2026-10")},
        {"id": 26, "question": "What is GST payable?", "expected": gst_net},
        {"id": 27, "question": "What is the largest expense?", "expected": largest_exp},
        {"id": 28, "question": "Total owner drawings", "expected": _cat_spend("3100")},
        {"id": 29, "question": "Total depreciation", "expected": _cat_spend("5800")},
        {"id": 30, "question": "How many unmatched bank lines are there?", "expected": int((df_bank["status"] == "UNMATCHED").sum())},
    ]
    return questions
