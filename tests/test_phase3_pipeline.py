"""Phase 3 tests: AI providers, ingestion, pipeline, and approval corrections loop."""

from __future__ import annotations

import io
import sqlite3
from pathlib import Path

import pytest

from core.ai_agent import propose_entry
from core.approval import approve_item, bulk_approve_low_risk, list_pending, reject_item
from core.db import get_connection, init_db
from core.ingest import extract_receipt_item, import_bank_csv
from core.pipeline import process
from core.providers.mock import MockProvider
from mock_data.receipts import generate_receipts


@pytest.fixture
def db_conn(tmp_path: Path) -> sqlite3.Connection:
    db_file = tmp_path / "test_p3.db"
    init_db(db_file)
    conn = get_connection(db_file)
    yield conn
    conn.close()


def test_mock_provider_parses_formats():
    prov = MockProvider(error_rate=0.0)
    ctx = {"coa": [], "similar_entries": [], "corrections": [], "gst_rates": {}}

    p_bank = prov.propose(
        {"source": "BANK", "date": "2026-11-02", "narration": "UPI/DR/123456789012/AAVIN DAIRY/ICICI/MILK", "debit_paise": 630000, "credit_paise": 0},
        ctx,
    )
    assert p_bank.confidence >= 0.90
    assert sum(l.debit_paise for l in p_bank.lines) == sum(l.credit_paise for l in p_bank.lines) == 630000
    assert any(l.account_code == "5000" for l in p_bank.lines)
    assert any(l.account_code == "1100" for l in p_bank.lines)

    p_msg = prov.propose(
        {"source": "MESSAGE", "date": "2026-11-03", "text": "paid ramesh 500 cash for transport"},
        ctx,
    )
    assert p_msg.payment_mode == "CASH"
    assert sum(l.debit_paise for l in p_msg.lines) == 50000
    assert any(l.account_code == "5300" for l in p_msg.lines)
    assert any(l.account_code == "1000" for l in p_msg.lines)

    p_k = prov.propose(
        {"source": "MESSAGE", "date": "2026-11-04", "text": "bought coffeebeans 2.5k cash"},
        ctx,
    )
    assert sum(l.debit_paise for l in p_k.lines) == 250000


def test_pipeline_auto_post_queue_and_error_rejection(db_conn: sqlite3.Connection):
    # Clean provider -> AUTO_POST for known, QUEUED for ambiguous
    res = process(
        db_conn,
        [
            {"source": "MESSAGE", "source_ref": "m1", "date": "2026-11-01", "text": "paid ramesh 500 cash for transport"},
            {"source": "BANK", "source_ref": "b1", "date": "2026-11-02", "narration": "IMPS/DR/991122/UNKNOWN PARTY", "debit_paise": 400000, "credit_paise": 0},
        ],
        provider=MockProvider(error_rate=0.0),
    )
    assert res["counts"]["auto_posted"] == 1
    assert res["counts"]["queued"] == 1
    assert res["counts"]["rejected"] == 0

    # High error rate provider -> BLOCK failures never reach ledger
    before_count = db_conn.execute("SELECT COUNT(DISTINCT entry_id) FROM ledger").fetchone()[0]
    res_err = process(
        db_conn,
        [
            {"source": "MESSAGE", "source_ref": f"err-{i}", "date": "2026-11-03", "text": f"paid ramesh {400+i} cash for transport"}
            for i in range(6)
        ],
        provider=MockProvider(error_rate=1.0),
    )
    after_count = db_conn.execute("SELECT COUNT(DISTINCT entry_id) FROM ledger").fetchone()[0]
    assert after_count == before_count
    assert res_err["counts"]["rejected"] == 6


def test_approval_corrections_learning_loop(db_conn: sqlite3.Connection):
    ambig_item = {
        "source": "BANK",
        "source_ref": "ambig-1",
        "date": "2026-11-08",
        "narration": "UPI/DR/661209331/GANESH TRADERS/PYTM",
        "debit_paise": 480000,
        "credit_paise": 0,
    }
    res = process(db_conn, [ambig_item], provider=MockProvider(error_rate=0.0))
    assert res["counts"]["queued"] == 1
    pending = list_pending(db_conn)
    assert len(pending) == 1
    q_id = pending[0]["id"]

    # Before edit: classified as 5900 Miscellaneous with low confidence
    assert any(l["account_code"] == "5900" for l in pending[0]["proposal"]["lines"])

    # Reviewer edits to 5000 Raw Materials (COGS)
    approve_res = approve_item(
        db_conn,
        queue_id=q_id,
        edited_lines=[
            {"account_code": "5000", "debit_paise": 480000, "credit_paise": 0},
            {"account_code": "1010", "debit_paise": 0, "credit_paise": 480000},
        ],
        note="Ganesh Traders supplies raw materials",
    )
    assert approve_res["status"] == "EDITED"
    assert approve_res["learned_account"] == "5000"

    # Reprocess a similar narration for GANESH TRADERS -> now auto-classified to 5000 with 0.95 confidence!
    new_prop = propose_entry(
        db_conn,
        {
            "source": "BANK",
            "date": "2026-11-15",
            "narration": "UPI/DR/771234567/GANESH TRADERS/HDFC",
            "debit_paise": 520000,
            "credit_paise": 0,
        },
        provider=MockProvider(error_rate=0.0),
    )
    assert new_prop.confidence == 0.95
    assert any(l.account_code == "5000" for l in new_prop.lines)


def test_bulk_approve_and_reject_and_ingest(db_conn: sqlite3.Connection, tmp_path: Path):
    csv_data = "date,narration,debit,credit,balance\n2026-11-01,ATM CASH WDL CHENNAI,10000.00,0.00,290000.00\n"
    imp1 = import_bank_csv(db_conn, io.StringIO(csv_data))
    imp2 = import_bank_csv(db_conn, io.StringIO(csv_data))
    assert imp1["imported_count"] == 1
    assert imp2["imported_count"] == 0
    assert imp2["skipped_duplicates"] == 1

    res = process(db_conn, imp1["items"], provider=MockProvider(error_rate=0.0))
    assert res["counts"]["queued"] == 1
    bulk = bulk_approve_low_risk(db_conn)
    assert bulk["approved_count"] == 1

    # Reject test
    res2 = process(
        db_conn,
        [{"source": "BANK", "source_ref": "rej-1", "date": "2026-11-05", "narration": "IMPS/DR/000/MYSTERY", "debit_paise": 100000, "credit_paise": 0}],
    )
    qid = res2["decisions"][0]["queue_id"]
    reject_item(db_conn, qid, note="Not a business expense")
    assert len(list_pending(db_conn)) == 0

    # P2 receipt extraction
    r_dir = tmp_path / "receipts"
    generate_receipts(r_dir)
    rec = extract_receipt_item("receipt_01_aavin.png", receipts_dir=r_dir)
    assert rec["vendor"] == "AAVIN DAIRY"
    assert rec["total_paise"] == 378000
