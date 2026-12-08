"""Database seeding & demo reset for Brew & Bites Café."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, Optional

from core.db import ROOT_DIR, get_connection, get_db_path, init_db
from core.ingest import import_bank_csv, load_messages_jsonl
from core.ledger import post_entry
from core.period_close import post_monthly_depreciation
from core.pipeline import process
from core.providers.mock import MockProvider
from mock_data.generate import generate_all


def seed_database(
    db_path: Optional[Path | str] = None,
    reset: bool = False,
    seed: int = 42,
) -> Dict[str, Any]:
    """Initialize DB, post opening balances, generate mock data, and process Dec-Oct history."""
    path = get_db_path(db_path)
    if reset and path.exists():
        for ext in ("", "-wal", "-shm"):
            p_ext = Path(str(path) + ext)
            if p_ext.exists():
                p_ext.unlink()

    init_db(path)
    mock_dir = ROOT_DIR / "data" / "mock"
    if not (mock_dir / "bank_statement.csv").exists():
        generate_all(output_dir=mock_dir, seed=seed)

    conn = get_connection(path)
    try:
        # Check if already seeded
        existing_je = conn.execute("SELECT COUNT(DISTINCT entry_id) FROM ledger").fetchone()[0]
        if existing_je > 0 and not reset:
            return {"already_seeded": True, "journal_entries": existing_je}

        # 1. Opening balances on 2025-12-01
        post_entry(
            conn,
            entry_date="2025-12-01",
            narration="Opening Balance (Cash, Bank, Equipment, Owner's Capital)",
            lines=[
                {"account_code": "1000", "debit_paise": 2_500_000, "credit_paise": 0},
                {"account_code": "1010", "debit_paise": 30_000_000, "credit_paise": 0},
                {"account_code": "1500", "debit_paise": 40_000_000, "credit_paise": 0},
                {"account_code": "3000", "debit_paise": 0, "credit_paise": 72_500_000},
            ],
            source="MANUAL",
            source_ref="OPENING-2025-12-01",
            created_by="SYSTEM",
        )

        # 2. Load budgets.csv
        with (mock_dir / "budgets.csv").open("r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                conn.execute(
                    "INSERT OR REPLACE INTO budgets (month, account_code, amount_paise) VALUES (?, ?, ?)",
                    (row["month"], row["account_code"], int(row["amount_paise"])),
                )

        # 3. Load ground_truth.jsonl
        gt_lines = (mock_dir / "ground_truth.jsonl").read_text(encoding="utf-8").splitlines()
        for line in gt_lines:
            if not line.strip():
                continue
            gt = json.loads(line)
            conn.execute(
                """
                INSERT OR IGNORE INTO ground_truth
                (txn_ref, expected_debit_account, expected_credit_account, expected_amount_paise, anomaly_type)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    gt["txn_ref"],
                    gt["expected_debit_account"],
                    gt["expected_credit_account"],
                    int(gt["expected_amount_paise"]),
                    gt.get("anomaly_type"),
                ),
            )
        conn.commit()

        # 4. Import and process Dec 2025 - Oct 2026 bank lines (leave Nov 2026 raw!)
        prov = MockProvider(error_rate=0.0, seed=seed)
        bank_imp = import_bank_csv(conn, mock_dir / "bank_statement.csv", max_date="2026-10-31")
        bank_res = process(conn, bank_imp["items"], provider=prov, reference_date="2026-12-07")

        # 5. Process Dec 2025 - Oct 2026 cash-only & non-duplicate messages
        all_msgs = load_messages_jsonl(mock_dir / "owner_messages.jsonl", max_date="2026-10-31")
        cash_msgs = [m for m in all_msgs if "cash" in m["text"].lower()]
        msg_res = process(conn, cash_msgs, provider=prov, reference_date="2026-12-07")

        # 6. Post monthly depreciation for Dec 2025 - Oct 2026
        hist_months = ["2025-12"] + [f"2026-{m:02d}" for m in range(1, 11)]
        for mo in hist_months:
            post_monthly_depreciation(conn, mo, actor="SYSTEM")

        return {
            "already_seeded": False,
            "bank_imported": bank_imp["imported_count"],
            "bank_pipeline": bank_res["counts"],
            "msg_pipeline": msg_res["counts"],
            "months_seeded": len(hist_months),
        }
    finally:
        conn.close()
