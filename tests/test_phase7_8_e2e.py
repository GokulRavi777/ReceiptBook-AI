"""Phase 7-8 & End-to-End tests: statements across all seeded months, business case, 30-Q benchmark, and full Nov close."""

from __future__ import annotations

import calendar
from pathlib import Path

import pytest

from core.approval import approve_item, bulk_approve_low_risk, list_pending
from core.businesscase import compute_business_case
from core.db import ROOT_DIR, get_connection
from core.ingest import import_bank_csv, load_messages_jsonl
from core.ledger import trial_balance
from core.period_close import get_close_checklist, lock_period, post_monthly_depreciation
from core.pipeline import process
from core.providers.mock import MockProvider
from core.reconcile import bank_reconciliation_statement, ignore_bank_line, run_reconciliation
from core.seed import seed_database
from core.statements import balance_sheet
from eval.qa_builder import build_qa_benchmark
from eval.run_eval import run_full_evaluation
from core.askbooks import ask_books


def test_business_case_defaults():
    bc = compute_business_case()
    assert bc["breakeven_users_starter"] == 84
    assert bc["starter_cm_inr"] == 239.0
    assert len(bc["scenarios"]) == 3
    assert len(bc["sensitivity"]) == 5


@pytest.mark.parametrize(
    "month",
    ["2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"],
)
def test_seeded_statements_balance_every_month(month: str):
    conn = get_connection(read_only=True)
    try:
        yr, mo = map(int, month.split("-"))
        last_d = calendar.monthrange(yr, mo)[1]
        as_of = f"{yr:04d}-{mo:02d}-{last_d:02d}"

        tb = trial_balance(conn, as_of=as_of)
        tot_d = sum(r["total_debit_paise"] for r in tb)
        tot_c = sum(r["total_credit_paise"] for r in tb)
        assert tot_d == tot_c

        bs = balance_sheet(conn, as_of)
        assert bs["balanced"] is True
        assert bs["difference_paise"] == 0
    finally:
        conn.close()


def test_askbooks_30_questions_benchmark():
    conn = get_connection(read_only=True)
    try:
        qa_list = build_qa_benchmark(conn)
        assert len(qa_list) == 30
        correct = 0
        for q in qa_list:
            ans = ask_books(conn, q["question"])
            if not ans["refused"] and ans["rows"]:
                vals = [v for v in ans["rows"][0].values() if isinstance(v, (int, float))]
                if vals and abs(float(vals[-1]) - float(q["expected"])) <= 1.0:
                    correct += 1
        assert correct >= 28
    finally:
        conn.close()


def test_end_to_end_seed_november_reconcile_close_eval(tmp_path: Path):
    db_file = tmp_path / "e2e.db"
    seed_database(db_path=db_file, reset=True)
    conn = get_connection(db_file)
    try:
        mock_dir = ROOT_DIR / "data" / "mock"
        imp = import_bank_csv(conn, mock_dir / "november_bank_statement.csv")
        assert imp["imported_count"] > 0

        prov = MockProvider(error_rate=0.0)
        res = process(conn, imp["items"], provider=prov)
        assert res["counts"]["auto_posted"] > 0

        msgs = [m for m in load_messages_jsonl(mock_dir / "november_messages.jsonl") if "cash" in m["text"].lower()]
        process(conn, msgs, provider=prov)

        # Resolve all pending items for 2026-11
        for item in list_pending(conn, month="2026-11"):
            approve_item(conn, item["id"], note="E2E test approval")

        # Reconcile and ignore any remaining unmatched/duplicate Nov bank lines
        rec = run_reconciliation(conn, month="2026-11", auto_apply=True)
        for b in rec["unmatched_bank_lines"]:
            ignore_bank_line(conn, b["id"], reason="E2E cleanup")
        for s in rec["all_suggested"]:
            ignore_bank_line(conn, s["id"], reason="E2E cleanup")

        brs = bank_reconciliation_statement(conn, as_of="2026-11-30")
        assert brs["difference_paise"] == 0

        post_monthly_depreciation(conn, "2026-11")
        chk = get_close_checklist(conn, "2026-11")
        assert chk["can_lock"] is True
        lock_period(conn, "2026-11")

        report = run_full_evaluation(db_path=db_file)
        assert report["ablation"][2]["ledger_error_rate_pct"] == 0.0
        assert (ROOT_DIR / "eval" / "results" / "eval_report.json").exists()
        assert (ROOT_DIR / "eval" / "results" / "eval_report.md").exists()
    finally:
        conn.close()


@pytest.mark.parametrize(
    "page_file",
    sorted(p.name for p in (ROOT_DIR / "app" / "pages").glob("*.py")),
)
def test_streamlit_pages_compile(page_file: str):
    p = ROOT_DIR / "app" / "pages" / page_file
    source = p.read_text(encoding="utf-8")
    compile(source, str(p), "exec")
