"""Expense anomaly detection: IsolationForest + IQR + duplicate detector."""

from __future__ import annotations

import math
import sqlite3
from collections import Counter, defaultdict
from datetime import date
from typing import Any, Dict, List, Optional

import numpy as np
from rapidfuzz import fuzz
from sklearn.ensemble import IsolationForest


def detect_anomalies(
    conn: sqlite3.Connection,
    month: Optional[str] = None,
) -> Dict[str, Any]:
    """Run IsolationForest(contamination=0.02, random_state=42), IQR rule, and duplicate detector."""
    month_clause = "AND substr(l.entry_date, 1, 7) = ?" if month else ""
    params: tuple[Any, ...] = (month,) if month else ()

    rows = conn.execute(
        f"""
        SELECT
            l.entry_id,
            l.entry_date,
            l.narration,
            l.source_ref,
            l.account_code,
            a.name AS account_name,
            l.debit_paise AS amount_paise
        FROM ledger l
        JOIN accounts a ON l.account_code = a.code
        WHERE l.status = 'POSTED'
          AND a.type = 'Expense'
          AND l.debit_paise > 0
          {month_clause}
        ORDER BY l.entry_date ASC, l.entry_id ASC
        """,
        params,
    ).fetchall()

    if not rows:
        return {"flagged": [], "all_points": [], "summary": {"total_expenses": 0, "flagged_count": 0}}

    records = [dict(r) for r in rows]

    # Group amounts by category for z-score and IQR
    by_cat: Dict[str, List[int]] = defaultdict(list)
    cp_counts: Counter = Counter()
    for r in records:
        by_cat[r["account_code"]].append(int(r["amount_paise"]))
        cp_key = r["narration"].split("/")[3] if "/" in r["narration"] and len(r["narration"].split("/")) > 3 else r["narration"][:25]
        r["cp_key"] = cp_key.upper().strip()
        cp_counts[r["cp_key"]] += 1

    cat_stats: Dict[str, Dict[str, float]] = {}
    for code, vals in by_cat.items():
        arr = np.array(vals, dtype=float)
        mean = float(np.mean(arr))
        std = float(np.std(arr))
        q1 = float(np.percentile(arr, 25))
        q3 = float(np.percentile(arr, 75))
        iqr = q3 - q1
        cat_stats[code] = {
            "mean": mean,
            "std": std,
            "q3": q3,
            "iqr": iqr,
            "upper_fence": q3 + 1.5 * iqr,
        }

    # Build feature matrix: [log_amount, z_score, day_of_week, counterparty_freq]
    X = []
    for r in records:
        amt = float(r["amount_paise"])
        st = cat_stats[r["account_code"]]
        z = (amt - st["mean"]) / st["std"] if st["std"] > 0 else 0.0
        dow = float(date.fromisoformat(r["entry_date"]).weekday())
        freq = float(cp_counts[r["cp_key"]])
        r["z_score"] = round(z, 2)
        X.append([math.log1p(amt), z, dow, freq])

    X_arr = np.array(X, dtype=float)
    iso_preds = np.ones(len(records), dtype=int)
    if len(records) >= 10:
        clf = IsolationForest(contamination=0.02, random_state=42)
        iso_preds = clf.fit_predict(X_arr)

    # Duplicate detector within 3 days
    dup_flags: Dict[int, str] = {}
    for i, r in enumerate(records):
        d_i = date.fromisoformat(r["entry_date"])
        for j in range(i):
            prev = records[j]
            if r["amount_paise"] == prev["amount_paise"] and r["account_code"] == prev["account_code"]:
                d_j = date.fromisoformat(prev["entry_date"])
                if abs((d_i - d_j).days) <= 3:
                    sim = fuzz.token_set_ratio(r["narration"].lower(), prev["narration"].lower())
                    if sim >= 85:
                        dup_flags[r["entry_id"]] = f"Potential duplicate of #{prev['entry_id']} ({prev['entry_date']})"
                        break

    flagged: List[Dict[str, Any]] = []
    all_points: List[Dict[str, Any]] = []

    for idx, r in enumerate(records):
        reasons: List[str] = []
        st = cat_stats[r["account_code"]]
        if iso_preds[idx] == -1:
            reasons.append("IsolationForest outlier")
        if st["iqr"] > 0 and r["amount_paise"] > st["upper_fence"] and len(by_cat[r["account_code"]]) >= 4:
            reasons.append(f"Above IQR fence (Q3 + 1.5*IQR = ₹{st['upper_fence']/100:,.2f})")
        if r["entry_id"] in dup_flags:
            reasons.append(dup_flags[r["entry_id"]])

        is_flagged = len(reasons) > 0
        severity = "HIGH" if len(reasons) >= 2 or r["z_score"] >= 3.0 else ("MEDIUM" if is_flagged else "NORMAL")

        pt = {
            "entry_id": r["entry_id"],
            "entry_date": r["entry_date"],
            "account_code": r["account_code"],
            "account_name": r["account_name"],
            "narration": r["narration"],
            "amount_paise": int(r["amount_paise"]),
            "amount_rupees": round(r["amount_paise"] / 100.0, 2),
            "z_score": r["z_score"],
            "flagged": is_flagged,
            "severity": severity,
            "reasons": "; ".join(reasons),
        }
        all_points.append(pt)
        if is_flagged:
            flagged.append(pt)

    return {
        "flagged": flagged,
        "all_points": all_points,
        "summary": {
            "total_expenses": len(records),
            "flagged_count": len(flagged),
        },
    }
