"""Phase 2 tests: deterministic mock data generator and seeded faults."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from mock_data.generate import generate_all


def _hash_dir(d: Path) -> dict[str, str]:
    hashes = {}
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.suffix in (".csv", ".jsonl", ".json"):
            hashes[str(p.relative_to(d))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return hashes


def test_mock_generator_deterministic_and_counts(tmp_path: Path):
    dir1 = tmp_path / "run1"
    dir2 = tmp_path / "run2"

    s1 = generate_all(output_dir=dir1, seed=42)
    s2 = generate_all(output_dir=dir2, seed=42)

    assert s1 == s2
    assert _hash_dir(dir1) == _hash_dir(dir2)

    # Check counts match Section 5
    assert 750 <= s1["bank_lines"] <= 1050
    assert 200 <= s1["messages"] <= 260
    assert s1["receipts"] == 10
    assert s1["fault_counts"] == {
        "duplicate_bank_lines": 14,
        "duplicate_messages": 6,
        "reconciliation_mismatches": 12,
        "outlier_expenses": 10,
        "ambiguous_narrations": 10,
        "messy_typo_messages": 8,
    }

    # Verify receipt PNG + sidecar JSON pairs exist
    receipts_dir = dir1 / "receipts"
    pngs = list(receipts_dir.glob("*.png"))
    jsons = list(receipts_dir.glob("*.json"))
    assert len(pngs) == 10
    assert len(jsons) == 10
    sample_sidecar = json.loads(jsons[0].read_text(encoding="utf-8"))
    assert sample_sidecar["simulated"] is True
