"""Phase 4 tests: reconciliation, financial statements, Excel export, and period close."""

from __future__ import annotations

import io
import sqlite3
from pathlib import Path

import openpyxl
import pytest

from core.db import get_connection, init_db
from core.ingest import import_bank_csv
from core.ledger import post_entry
from core.period_close import get_close_checklist, lock_period, post_monthly_depreciation, reopen_period
from core.reconcile import (
    bank_reconciliation_statement,
    confirm_suggestion,
    ignore_bank_line,
    reject_suggestion,
    run_reconciliation,
)
from core.statements import (
    balance_sheet,
    cash_flow_statement,
    export_statements_excel,
    financial_ratios,
    income_statement,
)


@pytest.fixture
def db_conn(tmp_path: Path) -> sqlite3.Connection:
    db_file = tmp_path / "test_p4.db"
    init_db(db_file)
    conn = get_connection(db_file)
    # Opening balances
    post_entry(
        conn,
        entry_date="2025-12-01",
        narration="Opening Balance",
        lines=[
            {"account_code": "1000", "debit_paise": 2500000, "credit_paise": 0},
            {"account_code": "1010", "debit_paise": 30000000, "credit_paise": 0},
            {"account_code": "1500", "debit_paise": 40000000, "credit_paise": 0},
            {"account_code": "3000", "debit_paise": 0, "credit_paise": 72500000},
        ],
        source="MANUAL",
    )
    yield conn
    conn.close()


def test_reconciliation_match_suggest_duplicate_and_brs(db_conn: sqlite3.Connection):
    # Ledger entries touching 1010
    post_entry(
        db_conn,
        entry_date="2026-01-05",
        narration="NEFT/DR/LANDLORD LAKSHMI PROPERTIES/RENT",
        lines=[
            {"account_code": "5100", "debit_paise": 4500000, "credit_paise": 0},
            {"account_code": "1010", "debit_paise": 0, "credit_paise": 4500000},
        ],
        source="MESSAGE",
    )
    post_entry(
        db_conn,
        entry_date="2026-01-10",
        narration="paid aavin dairy milk",
        lines=[
            {"account_code": "5000", "debit_paise": 600000, "credit_paise": 0},
            {"account_code": "1010", "debit_paise": 0, "credit_paise": 600000},
        ],
        source="MESSAGE",
    )

    csv_text = (
        "date,narration,debit,credit,balance\n"
        "2026-01-05,NEFT/DR/LANDLORD LAKSHMI PROPERTIES/RENT,45000.00,0.00,255000.00\n"
        "2026-01-05,NEFT/DR/LANDLORD LAKSHMI PROPERTIES/RENT ,45000.00,0.00,210000.00\n"
        "2026-01-12,UPI/DR/991122/AAVIN/SBI,6000.00,0.00,204000.00\n"
    )
    import_bank_csv(db_conn, io.StringIO(csv_text))
    res = run_reconciliation(db_conn, month="2026-01", auto_apply=True)

    assert len(res["matched"]) == 1
    assert len(res["suggested"]) == 1
    assert len(res["suspected_duplicates"]) == 1

    # Confirm suggestion, ignore duplicate
    sugg_id = res["suggested"][0]["bank_line_id"]
    confirm_suggestion(db_conn, sugg_id)
    dup_id = res["suspected_duplicates"][0]["bank_line_id"]
    ignore_bank_line(db_conn, dup_id, reason="Duplicate rent line")

    brs = bank_reconciliation_statement(db_conn, as_of="2026-01-31")
    assert brs["difference_paise"] == 0


def test_statements_balance_and_excel_export(db_conn: sqlite3.Connection):
    post_entry(
        db_conn,
        entry_date="2025-12-10",
        narration="POS SETTLEMENT",
        lines=[
            {"account_code": "1010", "debit_paise": 2100000, "credit_paise": 0},
            {"account_code": "4000", "debit_paise": 0, "credit_paise": 2000000},
            {"account_code": "2100", "debit_paise": 0, "credit_paise": 100000},
        ],
        source="BANK",
    )
    post_entry(
        db_conn,
        entry_date="2025-12-12",
        narration="Dairy purchase",
        lines=[
            {"account_code": "5000", "debit_paise": 500000, "credit_paise": 0},
            {"account_code": "1010", "debit_paise": 0, "credit_paise": 500000},
        ],
        source="BANK",
    )

    pnl = income_statement(db_conn, "2025-12-01", "2025-12-31")
    assert pnl["total_revenue_paise"] == 2000000
    assert pnl["net_profit_paise"] == 1500000

    bs = balance_sheet(db_conn, "2025-12-31")
    assert bs["balanced"] is True
    assert bs["difference_paise"] == 0

    cf = cash_flow_statement(db_conn, "2025-12-01", "2025-12-31")
    assert cf["operating_paise"] == 1600000

    rat = financial_ratios(db_conn, "2025-12-01", "2025-12-31")
    assert rat["gross_margin_pct"] == 75.0

    xlsx_bytes = export_statements_excel(db_conn, "2025-12-01", "2025-12-31")
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert "Income Statement" in wb.sheetnames
    assert "Balance Sheet" in wb.sheetnames


def test_period_close_depreciation_lock_reopen(db_conn: sqlite3.Connection):
    chk = get_close_checklist(db_conn, "2025-12")
    assert chk["depreciation_posted"] is False
    assert chk["can_lock"] is False

    post_monthly_depreciation(db_conn, "2025-12")
    chk2 = get_close_checklist(db_conn, "2025-12")
    assert chk2["depreciation_posted"] is True
    assert chk2["can_lock"] is True

    lock_period(db_conn, "2025-12")
    with pytest.raises(ValueError, match="reason is required"):
        reopen_period(db_conn, "2025-12", "")

    reopen_period(db_conn, "2025-12", "Adjusting missed invoice")
    chk3 = get_close_checklist(db_conn, "2025-12")
    assert chk3["status"] == "OPEN"
