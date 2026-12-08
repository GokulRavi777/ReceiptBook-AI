"""Phase 5 tests: anomaly detection, variance with numeric guard, forecast, and what-if."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pytest

from core.anomaly import detect_anomalies
from core.db import get_connection, init_db
from core.forecast import run_forecast, run_what_if
from core.ledger import post_entry
from core.providers.base import BaseLLMProvider
from core.variance import analyze_variance, verify_numeric_consistency


@pytest.fixture
def db_conn(tmp_path: Path) -> sqlite3.Connection:
    db_file = tmp_path / "test_p5.db"
    init_db(db_file)
    conn = get_connection(db_file)

    # Seed 60 days of cash flows + expenses for anomaly & forecast tests
    start = date(2026, 8, 1)
    for i in range(60):
        d = (start + timedelta(days=i)).isoformat()
        post_entry(
            conn,
            entry_date=d,
            narration="POS SETTLEMENT",
            lines=[
                {"account_code": "1010", "debit_paise": 2200000 + (i % 7) * 100000, "credit_paise": 0},
                {"account_code": "4000", "debit_paise": 0, "credit_paise": 2200000 + (i % 7) * 100000},
            ],
            source="BANK",
            commit=False,
        )
        if i % 7 == 0:
            post_entry(
                conn,
                entry_date=d,
                narration="UPI/DR/111/AAVIN DAIRY/ICICI/MILK",
                lines=[
                    {"account_code": "5000", "debit_paise": 700000, "credit_paise": 0},
                    {"account_code": "1010", "debit_paise": 0, "credit_paise": 700000},
                ],
                source="BANK",
                commit=False,
            )

    # Add 1 outlier expense in 2026-09
    post_entry(
        conn,
        entry_date="2026-09-15",
        narration="UPI/DR/999/AAVIN DAIRY/ICICI/BULK",
        lines=[
            {"account_code": "5000", "debit_paise": 9500000, "credit_paise": 0},
            {"account_code": "1010", "debit_paise": 0, "credit_paise": 9500000},
        ],
        source="BANK",
        commit=False,
    )
    # Add budget for 2026-09
    conn.execute("INSERT INTO budgets (month, account_code, amount_paise) VALUES ('2026-09', '5000', 3000000)")
    conn.commit()
    yield conn
    conn.close()


def test_anomaly_detection_catches_outlier(db_conn: sqlite3.Connection):
    res = detect_anomalies(db_conn)
    assert res["summary"]["flagged_count"] >= 1
    flagged_amts = [f["amount_paise"] for f in res["flagged"]]
    assert 9500000 in flagged_amts


def test_variance_and_numeric_guard(db_conn: sqlite3.Connection):
    class HallucinatingProvider(BaseLLMProvider):
        name = "fake_live"
        is_simulated = False

        def propose(self, raw_input, context, retry_error=None):
            raise NotImplementedError

        def generate_sql(self, question, schema_description, few_shots):
            raise NotImplementedError

        def generate_commentary(self, summary_data):
            return "Revenue was ₹99,99,999.00 which is a hallucinated number!"

    res = analyze_variance(db_conn, "2026-09", provider=HallucinatingProvider())
    assert res["commentary_source"] == "template"
    assert "99,99,999" not in res["commentary"]
    assert verify_numeric_consistency("Total revenue was 1000.00", {1000.0}) is True
    assert verify_numeric_consistency("Total revenue was 9999.00", {1000.0}) is False


def test_forecast_horizon_intervals_fallback_and_what_if(db_conn: sqlite3.Connection):
    fc = run_forecast(db_conn, horizon_days=90, force_fallback=False)
    assert len(fc["dates"]) == 90
    assert len(fc["balance_mean_paise"]) == 90
    for i in range(90):
        assert fc["balance_lower_95_paise"][i] <= fc["balance_lower_80_paise"][i] <= fc["balance_mean_paise"][i]
        assert fc["balance_mean_paise"][i] <= fc["balance_upper_80_paise"][i] <= fc["balance_upper_95_paise"][i]
    assert "model_mape" in fc["backtest"]
    assert "naive_smape" in fc["backtest"]

    fc_fb = run_forecast(db_conn, horizon_days=90, force_fallback=True)
    assert "ExponentialSmoothing" in fc_fb["model_used"] or "Fallback" in fc_fb["model_used"]
    assert len(fc_fb["balance_mean_paise"]) == 90

    wi = run_what_if(db_conn, fc, supplier_delay_days=15)
    assert wi["delta"]["day_30"] > 0
