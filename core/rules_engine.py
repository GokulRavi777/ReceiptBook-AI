"""Deterministic accounting rules engine (V1-V9).

Core principle: AI proposes, accounting rules dispose.
"""

from __future__ import annotations

import hashlib
import math
import sqlite3
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from core.db import get_setting
from core.money import format_inr
from core.schemas import JournalProposal, RuleResult, ValidationOutcome


def _proposal_hash(proposal: JournalProposal) -> str:
    total = sum(l.debit_paise for l in proposal.lines)
    raw = f"{proposal.date}|{proposal.narration.strip().lower()}|{total}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def validate_proposal(
    conn: sqlite3.Connection,
    proposal: JournalProposal,
    source_hash: Optional[str] = None,
    reference_date: Optional[str] = None,
    confidence_threshold: Optional[float] = None,
) -> ValidationOutcome:
    """Run all deterministic rules V1-V9 against a JournalProposal."""
    results: List[RuleResult] = []

    if confidence_threshold is None:
        confidence_threshold = float(get_setting(conn, "CONFIDENCE_THRESHOLD", "0.80") or "0.80")

    ref_date_str = reference_date or date.today().isoformat()

    # V1: Debits = credits (BLOCK)
    total_debit = sum(l.debit_paise for l in proposal.lines)
    total_credit = sum(l.credit_paise for l in proposal.lines)
    v1_pass = total_debit == total_credit and total_debit > 0
    results.append(
        RuleResult(
            rule="V1",
            severity="BLOCK",
            passed=v1_pass,
            message=(
                f"Balanced: debits = credits = {format_inr(total_debit)}"
                if v1_pass
                else f"Unbalanced: debits {format_inr(total_debit)} != credits {format_inr(total_credit)}"
            ),
        )
    )

    # V2: All accounts exist and are active (BLOCK)
    acct_map: Dict[str, Dict[str, Any]] = {}
    bad_accounts: List[str] = []
    for l in proposal.lines:
        row = conn.execute(
            "SELECT code, name, type, active FROM accounts WHERE code = ?", (l.account_code,)
        ).fetchone()
        if row is None or row["active"] != 1:
            bad_accounts.append(l.account_code)
        else:
            acct_map[l.account_code] = dict(row)
    v2_pass = len(bad_accounts) == 0
    results.append(
        RuleResult(
            rule="V2",
            severity="BLOCK",
            passed=v2_pass,
            message="All accounts exist and are active"
            if v2_pass
            else f"Unknown or inactive accounts: {', '.join(bad_accounts)}",
        )
    )

    # V3: At least 2 lines, one side per line, positive amounts (BLOCK)
    v3_errors: List[str] = []
    if len(proposal.lines) < 2:
        v3_errors.append("fewer than 2 lines")
    for idx, l in enumerate(proposal.lines):
        if l.debit_paise < 0 or l.credit_paise < 0:
            v3_errors.append(f"line {idx + 1} has negative amount")
        elif not ((l.debit_paise > 0 and l.credit_paise == 0) or (l.credit_paise > 0 and l.debit_paise == 0)):
            v3_errors.append(f"line {idx + 1} must have exactly one positive side")
    v3_pass = len(v3_errors) == 0
    results.append(
        RuleResult(
            rule="V3",
            severity="BLOCK",
            passed=v3_pass,
            message="Line structure valid" if v3_pass else "; ".join(v3_errors),
        )
    )

    # V4: GST split correct within ₹1 (100 paise) when tax rate declared or tax lines present (BLOCK)
    tax_lines = [l for l in proposal.lines if l.account_code in ("1100", "2100")]
    tax_paise = sum(l.debit_paise + l.credit_paise for l in tax_lines)
    # Base lines are non-tax, non-settlement (not 1000, 1010, 1200, 2000)
    base_lines = [
        l for l in proposal.lines if l.account_code not in ("1100", "2100", "1000", "1010", "1200", "2000")
    ]
    base_paise = sum(l.debit_paise + l.credit_paise for l in base_lines)

    v4_pass = True
    v4_msg = "No GST declared or tax lines"
    if proposal.tax_rate > 0:
        if not tax_lines:
            v4_pass = False
            v4_msg = f"Tax rate {proposal.tax_rate:.0%} declared but no GST line (1100/2100) present"
        elif base_paise <= 0:
            v4_pass = False
            v4_msg = "GST line present without a valid taxable base line"
        else:
            expected_tax = round(base_paise * proposal.tax_rate)
            if abs(tax_paise - expected_tax) > 100:
                v4_pass = False
                v4_msg = (
                    f"GST mismatch: got {format_inr(tax_paise)}, "
                    f"expected {format_inr(expected_tax)} at {proposal.tax_rate:.0%}"
                )
            else:
                v4_msg = f"GST split valid ({format_inr(tax_paise)} vs expected {format_inr(expected_tax)})"
    elif tax_lines:
        # Tax lines present without declared tax_rate: check against 5% or 18%
        if base_paise <= 0:
            v4_pass = False
            v4_msg = "GST line present without taxable base line"
        else:
            matches_5 = abs(tax_paise - round(base_paise * 0.05)) <= 100
            matches_18 = abs(tax_paise - round(base_paise * 0.18)) <= 100
            if not (matches_5 or matches_18):
                v4_pass = False
                v4_msg = f"GST line {format_inr(tax_paise)} does not match 5% or 18% of base {format_inr(base_paise)}"
            else:
                v4_msg = f"GST line {format_inr(tax_paise)} matches standard GST rate"

    results.append(RuleResult(rule="V4", severity="BLOCK", passed=v4_pass, message=v4_msg))

    # V5: Period is open and date is not in the future (BLOCK)
    v5_pass = True
    v5_msg = "Period is open and date is valid"
    try:
        parsed_date = datetime.strptime(proposal.date, "%Y-%m-%d").date()
        ref_dt = datetime.strptime(ref_date_str, "%Y-%m-%d").date()
        if parsed_date > ref_dt:
            v5_pass = False
            v5_msg = f"Entry date {proposal.date} is in the future (after {ref_date_str})"
        else:
            month = proposal.date[:7]
            p_row = conn.execute("SELECT status FROM periods WHERE month = ?", (month,)).fetchone()
            if p_row is not None and p_row["status"] == "CLOSED":
                v5_pass = False
                v5_msg = f"Period {month} is CLOSED"
    except ValueError:
        v5_pass = False
        v5_msg = f"Invalid date format: {proposal.date!r} (expected YYYY-MM-DD)"

    results.append(RuleResult(rule="V5", severity="BLOCK", passed=v5_pass, message=v5_msg))

    # V6: Duplicate: same hash, or same amount and counterparty within 3 days (REVIEW)
    v6_pass = True
    v6_msg = "No duplicate detected"
    if source_hash:
        dup_hash = conn.execute(
            "SELECT entry_id FROM ledger WHERE source_ref = ? AND status = 'POSTED' LIMIT 1",
            (source_hash,),
        ).fetchone()
        if dup_hash:
            v6_pass = False
            v6_msg = f"Duplicate source_ref hash matches entry #{dup_hash['entry_id']}"

    if v6_pass and total_debit > 0 and v5_pass:
        try:
            d0 = datetime.strptime(proposal.date, "%Y-%m-%d").date()
            d_min = (d0 - timedelta(days=3)).isoformat()
            d_max = (d0 + timedelta(days=3)).isoformat()
            cp = proposal.counterparty.strip().lower()
            candidates = conn.execute(
                """
                SELECT entry_id AS id, entry_date, narration, SUM(debit_paise) AS amt
                FROM ledger
                WHERE status = 'POSTED'
                  AND entry_date BETWEEN ? AND ?
                GROUP BY entry_id
                HAVING amt = ?
                """,
                (d_min, d_max, total_debit),
            ).fetchall()
            for c in candidates:
                narr_l = c["narration"].lower()
                if (cp and cp in narr_l) or (
                    proposal.narration.strip().lower() == narr_l
                ):
                    v6_pass = False
                    v6_msg = (
                        f"Potential duplicate of entry #{c['id']} "
                        f"({c['entry_date']}, {format_inr(int(c['amt']))})"
                    )
                    break
        except ValueError:
            pass

    results.append(RuleResult(rule="V6", severity="REVIEW", passed=v6_pass, message=v6_msg))

    # V7: Payment mode consistent with credit/settlement side; sales credit an income account (REVIEW)
    v7_issues: List[str] = []
    codes_debit = {l.account_code for l in proposal.lines if l.debit_paise > 0}
    codes_credit = {l.account_code for l in proposal.lines if l.credit_paise > 0}
    all_codes = codes_debit | codes_credit

    if proposal.payment_mode == "CASH" and "1000" not in all_codes:
        v7_issues.append("payment_mode=CASH but Cash (1000) not in entry")
    elif proposal.payment_mode == "BANK" and "1010" not in all_codes:
        v7_issues.append("payment_mode=BANK but Bank (1010) not in entry")
    elif proposal.payment_mode == "AP" and "2000" not in all_codes:
        v7_issues.append("payment_mode=AP but Accounts Payable (2000) not in entry")
    elif proposal.payment_mode == "AR" and "1200" not in all_codes:
        v7_issues.append("payment_mode=AR but Accounts Receivable (1200) not in entry")

    for l in proposal.lines:
        info = acct_map.get(l.account_code)
        if info and info["type"] == "Income" and l.debit_paise > 0:
            v7_issues.append(f"Income account {l.account_code} should be credited, not debited")

    v7_pass = len(v7_issues) == 0
    results.append(
        RuleResult(
            rule="V7",
            severity="REVIEW",
            passed=v7_pass,
            message="Payment mode and account sides consistent" if v7_pass else "; ".join(v7_issues),
        )
    )

    # V8: Confidence >= CONFIDENCE_THRESHOLD (REVIEW)
    v8_pass = proposal.confidence >= confidence_threshold
    results.append(
        RuleResult(
            rule="V8",
            severity="REVIEW",
            passed=v8_pass,
            message=(
                f"Confidence {proposal.confidence:.2f} >= {confidence_threshold:.2f}"
                if v8_pass
                else f"Low confidence {proposal.confidence:.2f} < {confidence_threshold:.2f}"
            ),
        )
    )

    # V9: Amount sanity: above category mean + 3 std dev, or over ₹50,000 for non-capital expense (REVIEW)
    v9_issues: List[str] = []
    for l in proposal.lines:
        info = acct_map.get(l.account_code)
        if info and info["type"] == "Expense" and l.debit_paise > 0:
            amt = l.debit_paise
            if amt > 5_000_000:  # ₹50,000
                v9_issues.append(
                    f"Non-capital expense {l.account_code} ({format_inr(amt)}) exceeds ₹50,000.00"
                )
                continue
            hist = conn.execute(
                """
                SELECT debit_paise
                FROM ledger
                WHERE account_code = ? AND debit_paise > 0 AND status = 'POSTED'
                """,
                (l.account_code,),
            ).fetchall()
            if len(hist) >= 5:
                vals = [int(r["debit_paise"]) for r in hist]
                mean = sum(vals) / len(vals)
                var = sum((v - mean) ** 2 for v in vals) / len(vals)
                std = math.sqrt(var)
                if std > 0 and amt > mean + 3 * std:
                    v9_issues.append(
                        f"Expense {l.account_code} ({format_inr(amt)}) exceeds mean + 3*std ({format_inr(int(mean + 3 * std))})"
                    )

    v9_pass = len(v9_issues) == 0
    results.append(
        RuleResult(
            rule="V9",
            severity="REVIEW",
            passed=v9_pass,
            message="Amount within normal range" if v9_pass else "; ".join(v9_issues),
        )
    )

    block_failures = [r.rule for r in results if not r.passed and r.severity == "BLOCK"]
    review_flags = [r.rule for r in results if not r.passed and r.severity == "REVIEW"]

    if block_failures:
        decision = "REJECTED"
    elif review_flags:
        decision = "QUEUED"
    else:
        decision = "AUTO_POST"

    return ValidationOutcome(
        decision=decision,
        results=results,
        block_failures=block_failures,
        review_flags=review_flags,
    )
