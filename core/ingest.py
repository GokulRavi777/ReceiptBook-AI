"""Ingestion helpers for bank CSVs, owner messages JSONL, and P2 receipts."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from core.db import ROOT_DIR, bump_db_version
from core.money import to_paise

REQUIRED_BANK_COLUMNS = {"date", "narration", "debit", "credit", "balance"}


def compute_import_hash(txn_date: str, narration: str, debit_paise: int, credit_paise: int, balance_paise: int) -> str:
    raw = f"{txn_date}|{narration.strip()}|{debit_paise}|{credit_paise}|{balance_paise}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def import_bank_csv(
    conn: sqlite3.Connection,
    csv_source: Union[str, Path, io.StringIO],
    max_date: Optional[str] = None,
    min_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate and import bank statement CSV rows, deduping by import_hash."""
    if isinstance(csv_source, (str, Path)):
        text = Path(csv_source).read_text(encoding="utf-8")
        reader = csv.DictReader(io.StringIO(text))
    else:
        csv_source.seek(0)
        reader = csv.DictReader(csv_source)

    if not reader.fieldnames or not REQUIRED_BANK_COLUMNS.issubset(set(reader.fieldnames)):
        raise ValueError(
            f"Bank CSV must contain columns {sorted(REQUIRED_BANK_COLUMNS)}; got {reader.fieldnames}"
        )

    imported_items: List[Dict[str, Any]] = []
    skipped = 0

    for row in reader:
        txn_date = row["date"].strip()
        if max_date and txn_date > max_date:
            continue
        if min_date and txn_date < min_date:
            continue

        narration = row["narration"].strip()
        debit_paise = to_paise(row["debit"] or "0")
        credit_paise = to_paise(row["credit"] or "0")
        balance_paise = to_paise(row["balance"] or "0")
        imp_hash = compute_import_hash(txn_date, narration, debit_paise, credit_paise, balance_paise)

        cur = conn.execute(
            """
            INSERT OR IGNORE INTO bank_statement_lines
            (txn_date, narration, debit_paise, credit_paise, balance_paise, status, import_hash)
            VALUES (?, ?, ?, ?, ?, 'UNMATCHED', ?)
            """,
            (txn_date, narration, debit_paise, credit_paise, balance_paise, imp_hash),
        )
        if cur.rowcount == 0:
            skipped += 1
        else:
            imported_items.append(
                {
                    "source": "BANK",
                    "source_ref": imp_hash,
                    "bank_line_id": cur.lastrowid,
                    "date": txn_date,
                    "narration": narration,
                    "debit_paise": debit_paise,
                    "credit_paise": credit_paise,
                }
            )

    bump_db_version(conn)
    conn.commit()
    return {
        "imported_count": len(imported_items),
        "skipped_duplicates": skipped,
        "items": imported_items,
    }


def load_messages_jsonl(
    jsonl_source: Union[str, Path],
    max_date: Optional[str] = None,
    min_date: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Load owner messages from a JSONL file as pipeline input items."""
    lines = Path(jsonl_source).read_text(encoding="utf-8").splitlines()
    items: List[Dict[str, Any]] = []
    for idx, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        d = obj.get("date", "")
        if max_date and d > max_date:
            continue
        if min_date and d < min_date:
            continue
        raw_hash = hashlib.sha256(f"{d}|{obj.get('text', '')}|{obj.get('txn_ref', idx)}".encode()).hexdigest()
        items.append(
            {
                "source": "MESSAGE",
                "source_ref": obj.get("txn_ref") or raw_hash,
                "date": d,
                "text": obj.get("text", ""),
                "narration": obj.get("text", ""),
            }
        )
    return items


def extract_receipt_item(
    filename: str,
    receipts_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """P2 receipt extractor: reads sidecar JSON by filename for simulated receipts."""
    r_dir = receipts_dir or (ROOT_DIR / "data" / "mock" / "receipts")
    stem = Path(filename).stem
    sidecar_path = r_dir / f"{stem}.json"
    if not sidecar_path.exists():
        raise FileNotFoundError(
            f"No sidecar JSON found for receipt {filename!r} in {r_dir}. "
            "In simulated mode, upload one of the generated sample receipts."
        )
    data = json.loads(sidecar_path.read_text(encoding="utf-8"))
    total_paise = to_paise(data["total_rupees"])
    return {
        "source": "RECEIPT",
        "source_ref": f"REC-{stem}",
        "date": data["date"],
        "vendor": data["vendor"],
        "narration": data["narration"],
        "total_paise": total_paise,
        "tax_rate": data.get("tax_rate", 0.0),
        "account_code": data.get("account_code", ""),
        "payment_mode": data.get("payment_mode", "BANK"),
    }
