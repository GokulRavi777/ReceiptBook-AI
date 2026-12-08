"""Phase 1 tests: money, ledger invariants, audit chain, and rules engine V1-V9."""

from __future__ import annotations

import random
import sqlite3
from pathlib import Path

import pytest

from core.audit import append_audit, restore_tamper, simulate_tamper, verify_chain
from core.db import get_connection, init_db
from core.ledger import LedgerError, account_ledger, post_entry, reverse_entry, trial_balance
from core.money import format_inr, parse_inr, to_paise
from core.rules_engine import validate_proposal
from core.schemas import JournalProposal, ProposalLine


@pytest.fixture
def db_conn(tmp_path: Path) -> sqlite3.Connection:
    db_file = tmp_path / "test.db"
    init_db(db_file)
    conn = get_connection(db_file)
    yield conn
    conn.close()


# --- Money tests ---

def test_money_paise_and_formatting():
    assert to_paise(125000.50) == 12500050
    assert to_paise("1,25,000.50") == 12500050
    assert format_inr(12500050) == "₹1,25,000.50"
    assert format_inr(-50000) == "-₹500.00"
    assert format_inr(0) == "₹0.00"
    assert format_inr(10000000) == "₹1,00,000.00"
    assert parse_inr("₹1,25,000.50") == 12500050


# --- Ledger invariant tests ---

def test_ledger_post_and_balance(db_conn: sqlite3.Connection):
    eid = post_entry(
        db_conn,
        entry_date="2025-12-01",
        narration="Opening Cash",
        lines=[
            {"account_code": "1000", "debit_paise": 2500000, "credit_paise": 0},
            {"account_code": "3000", "debit_paise": 0, "credit_paise": 2500000},
        ],
        source="MANUAL",
    )
    assert eid > 0
    tb = trial_balance(db_conn)
    tot_d = sum(r["total_debit_paise"] for r in tb)
    tot_c = sum(r["total_credit_paise"] for r in tb)
    assert tot_d == tot_c == 2500000


def test_ledger_rejects_unbalanced_service_and_db_trigger(db_conn: sqlite3.Connection):
    with pytest.raises(LedgerError, match="Unbalanced"):
        post_entry(
            db_conn,
            entry_date="2025-12-01",
            narration="Bad entry",
            lines=[
                {"account_code": "1000", "debit_paise": 1000, "credit_paise": 0},
                {"account_code": "3000", "debit_paise": 0, "credit_paise": 900},
            ],
            source="MANUAL",
        )

    # Also verify DB trigger directly on unified ledger table
    db_conn.execute(
        "INSERT INTO ledger (entry_id, entry_date, narration, account_code, debit_paise, credit_paise, source, status, created_by, created_at) "
        "VALUES (999, '2025-12-01', 'Direct', '1000', 500, 0, 'MANUAL', 'DRAFT', 'SYSTEM', '2025-12-01T00:00:00Z')"
    )
    db_conn.execute(
        "INSERT INTO ledger (entry_id, entry_date, narration, account_code, debit_paise, credit_paise, source, status, created_by, created_at) "
        "VALUES (999, '2025-12-01', 'Direct', '3000', 0, 400, 'MANUAL', 'DRAFT', 'SYSTEM', '2025-12-01T00:00:00Z')"
    )
    with pytest.raises(sqlite3.IntegrityError, match="DB_INVARIANT_ERROR"):
        db_conn.execute("UPDATE ledger SET status = 'POSTED' WHERE entry_id = 999")
    db_conn.rollback()


def test_ledger_append_only_triggers(db_conn: sqlite3.Connection):
    eid = post_entry(
        db_conn,
        entry_date="2025-12-01",
        narration="Milk purchase",
        lines=[
            {"account_code": "5000", "debit_paise": 50000, "credit_paise": 0},
            {"account_code": "1000", "debit_paise": 0, "credit_paise": 50000},
        ],
        source="MESSAGE",
    )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db_conn.execute("DELETE FROM ledger WHERE entry_id = ?", (eid,))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db_conn.execute("UPDATE ledger SET debit_paise = 60000 WHERE entry_id = ?", (eid,))


def test_ledger_reversal_and_running_balance(db_conn: sqlite3.Connection):
    eid = post_entry(
        db_conn,
        entry_date="2025-12-02",
        narration="Bought sugar",
        lines=[
            {"account_code": "5000", "debit_paise": 20000, "credit_paise": 0},
            {"account_code": "1000", "debit_paise": 0, "credit_paise": 20000},
        ],
        source="MESSAGE",
    )
    rev_id = reverse_entry(db_conn, eid, reason="Duplicate entry")
    orig = db_conn.execute("SELECT status FROM ledger WHERE entry_id = ? LIMIT 1", (eid,)).fetchone()
    rev = db_conn.execute("SELECT reverses_entry_id, status FROM ledger WHERE entry_id = ? LIMIT 1", (rev_id,)).fetchone()
    assert orig["status"] == "REVERSED"
    assert rev["status"] == "POSTED"
    assert rev["reverses_entry_id"] == eid

    al = account_ledger(db_conn, "5000")
    assert len(al) == 2
    assert al[-1]["running_balance_paise"] == 0


def test_ledger_closed_period_rejection(db_conn: sqlite3.Connection):
    db_conn.execute("UPDATE periods SET status = 'CLOSED' WHERE month = '2025-12'")
    db_conn.commit()
    with pytest.raises(LedgerError, match="CLOSED"):
        post_entry(
            db_conn,
            entry_date="2025-12-15",
            narration="Late entry",
            lines=[
                {"account_code": "5000", "debit_paise": 10000, "credit_paise": 0},
                {"account_code": "1000", "debit_paise": 0, "credit_paise": 10000},
            ],
            source="MANUAL",
        )


def test_ledger_random_entry_invariants(db_conn: sqlite3.Connection):
    rng = random.Random(42)
    for i in range(20):
        amt = rng.randint(100, 500000)
        post_entry(
            db_conn,
            entry_date="2026-01-10",
            narration=f"Random txn {i}",
            lines=[
                {"account_code": "5000", "debit_paise": amt, "credit_paise": 0},
                {"account_code": "1010", "debit_paise": 0, "credit_paise": amt},
            ],
            source="BANK",
        )
    tb = trial_balance(db_conn)
    assert sum(r["total_debit_paise"] for r in tb) == sum(r["total_credit_paise"] for r in tb)


# --- Audit chain tests ---

def test_audit_chain_verify_tamper_restore(db_conn: sqlite3.Connection):
    for i in range(3):
        append_audit(db_conn, "SYSTEM", "TEST", "test_entity", i, {"step": i})
    db_conn.commit()

    res = verify_chain(db_conn)
    assert res["valid"] is True
    assert res["total"] == 3

    tamper_info = simulate_tamper(db_conn)
    res_bad = verify_chain(db_conn)
    assert res_bad["valid"] is False
    assert res_bad["broken_id"] == tamper_info["tampered_id"]

    assert restore_tamper(db_conn) is True
    res_restored = verify_chain(db_conn)
    assert res_restored["valid"] is True


# --- Rules engine V1-V9 tests (pass + fail for each) ---

def _base_proposal(**overrides) -> JournalProposal:
    data = {
        "date": "2026-01-15",
        "narration": "Paid dairy vendor",
        "lines": [
            ProposalLine(account_code="5000", debit_paise=100000, credit_paise=0),
            ProposalLine(account_code="1100", debit_paise=5000, credit_paise=0),
            ProposalLine(account_code="1010", debit_paise=0, credit_paise=105000),
        ],
        "payment_mode": "BANK",
        "counterparty": "Aavin Dairy",
        "tax_rate": 0.05,
        "confidence": 0.95,
        "reasoning": "Matched dairy vendor",
    }
    data.update(overrides)
    return JournalProposal(**data)


def test_rules_all_pass(db_conn: sqlite3.Connection):
    outcome = validate_proposal(db_conn, _base_proposal(), reference_date="2026-12-07")
    assert outcome.decision == "AUTO_POST"
    assert all(r.passed for r in outcome.results)


def test_rules_v1_unbalanced(db_conn: sqlite3.Connection):
    p = _base_proposal(
        lines=[
            ProposalLine(account_code="5000", debit_paise=100000, credit_paise=0),
            ProposalLine(account_code="1010", debit_paise=0, credit_paise=90000),
        ],
        tax_rate=0.0,
    )
    out = validate_proposal(db_conn, p, reference_date="2026-12-07")
    assert out.decision == "REJECTED"
    assert "V1" in out.block_failures


def test_rules_v2_bad_account(db_conn: sqlite3.Connection):
    p = _base_proposal(
        lines=[
            ProposalLine(account_code="9999", debit_paise=100000, credit_paise=0),
            ProposalLine(account_code="1010", debit_paise=0, credit_paise=100000),
        ],
        tax_rate=0.0,
    )
    out = validate_proposal(db_conn, p, reference_date="2026-12-07")
    assert out.decision == "REJECTED"
    assert "V2" in out.block_failures


def test_rules_v3_single_line(db_conn: sqlite3.Connection):
    p = _base_proposal(
        lines=[ProposalLine(account_code="5000", debit_paise=100000, credit_paise=0)],
        tax_rate=0.0,
    )
    out = validate_proposal(db_conn, p, reference_date="2026-12-07")
    assert out.decision == "REJECTED"
    assert "V3" in out.block_failures


def test_rules_v4_bad_gst(db_conn: sqlite3.Connection):
    p = _base_proposal(
        lines=[
            ProposalLine(account_code="5000", debit_paise=100000, credit_paise=0),
            ProposalLine(account_code="1100", debit_paise=18000, credit_paise=0),
            ProposalLine(account_code="1010", debit_paise=0, credit_paise=118000),
        ],
        tax_rate=0.05,
    )
    out = validate_proposal(db_conn, p, reference_date="2026-12-07")
    assert out.decision == "REJECTED"
    assert "V4" in out.block_failures


def test_rules_v5_closed_period_and_future(db_conn: sqlite3.Connection):
    db_conn.execute("UPDATE periods SET status = 'CLOSED' WHERE month = '2026-01'")
    db_conn.commit()
    out_closed = validate_proposal(db_conn, _base_proposal(), reference_date="2026-12-07")
    assert out_closed.decision == "REJECTED"
    assert "V5" in out_closed.block_failures

    out_future = validate_proposal(db_conn, _base_proposal(date="2027-05-01"), reference_date="2026-12-07")
    assert out_future.decision == "REJECTED"
    assert "V5" in out_future.block_failures


def test_rules_v6_duplicate(db_conn: sqlite3.Connection):
    post_entry(
        db_conn,
        entry_date="2026-01-15",
        narration="Paid Aavin Dairy",
        lines=[
            {"account_code": "5000", "debit_paise": 100000, "credit_paise": 0},
            {"account_code": "1100", "debit_paise": 5000, "credit_paise": 0},
            {"account_code": "1010", "debit_paise": 0, "credit_paise": 105000},
        ],
        source="BANK",
        source_ref="hash-123",
    )
    out = validate_proposal(db_conn, _base_proposal(), source_hash="hash-123", reference_date="2026-12-07")
    assert out.decision == "QUEUED"
    assert "V6" in out.review_flags


def test_rules_v7_payment_mode_mismatch(db_conn: sqlite3.Connection):
    p = _base_proposal(payment_mode="CASH")  # lines use 1010 Bank, not 1000 Cash
    out = validate_proposal(db_conn, p, reference_date="2026-12-07")
    assert out.decision == "QUEUED"
    assert "V7" in out.review_flags


def test_rules_v8_low_confidence(db_conn: sqlite3.Connection):
    p = _base_proposal(confidence=0.45)
    out = validate_proposal(db_conn, p, reference_date="2026-12-07")
    assert out.decision == "QUEUED"
    assert "V8" in out.review_flags


def test_rules_v9_amount_sanity(db_conn: sqlite3.Connection):
    p = _base_proposal(
        lines=[
            ProposalLine(account_code="5000", debit_paise=6000000, credit_paise=0),  # ₹60,000 > ₹50,000
            ProposalLine(account_code="1010", debit_paise=0, credit_paise=6000000),
        ],
        tax_rate=0.0,
    )
    out = validate_proposal(db_conn, p, reference_date="2026-12-07")
    assert out.decision == "QUEUED"
    assert "V9" in out.review_flags
