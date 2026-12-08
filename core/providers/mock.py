"""Deterministic MockProvider (default offline provider, no API keys)."""

from __future__ import annotations

import hashlib
import random
import re
from typing import Any, Dict, List, Optional, Tuple

from rapidfuzz import fuzz

from core.coa import COA_BY_CODE
from core.money import to_paise
from core.providers.base import BaseLLMProvider
from core.schemas import JournalProposal, ProposalLine
from mock_data.lexicon import COUNTERPARTIES, KEYWORDS


def _extract_amount_paise_from_text(text: str) -> int:
    """Extract rupee amount from natural text (supports ₹, rs, k suffix)."""
    # Match patterns like 2.5k, 5k, ₹1,200.50, rs 350, 12000
    m_k = re.search(r"(?:₹|rs\.?\s*)?(\d+(?:\.\d+)?)\s*k\b", text, flags=re.IGNORECASE)
    if m_k:
        return to_paise(float(m_k.group(1)) * 1000.0)

    m_num = re.search(r"(?:₹|rs\.?\s*)?(\d[\d,]*(?:\.\d{1,2})?)(?:\s*rs)?", text, flags=re.IGNORECASE)
    if m_num:
        val = m_num.group(1).replace(",", "")
        try:
            return to_paise(val)
        except Exception:
            return 0
    return 0


def _parse_bank_narration(narration: str) -> Tuple[str, str, str]:
    """Parse UPI/NEFT/POS/CHQ/ATM bank narration -> (channel, direction, counterparty)."""
    upper = narration.upper().strip()
    if "ATM CASH WDL" in upper:
        return "ATM", "DR", "ATM CASH"
    if "POS SETTLEMENT" in upper or "PAYTM SETTLEMENT" in upper or "RAZORPAY SETTLEMENT" in upper:
        return "POS", "CR", "PAYTM SETTLEMENT"
    if "BANK CHARGES" in upper or "SMS FEE" in upper:
        return "BANK", "DR", "HDFC BANK CHARGES"

    m_upi = re.match(r"^(UPI|NEFT|POS|CHQ|IMPS)/(CR|DR)/(?:\d+/)?([^/]+)", upper)
    if m_upi:
        chan, direction, cp = m_upi.group(1), m_upi.group(2), m_upi.group(3).strip()
        # Strip leading LANDLORD prefix if present
        cp = re.sub(r"^LANDLORD\s+", "", cp)
        return chan, direction, cp

    return "BANK", "DR", upper[:30]


class MockProvider(BaseLLMProvider):
    """Fully deterministic mock AI provider with optional error injection."""

    name = "mock"
    is_simulated = True

    def __init__(self, error_rate: float = 0.0, seed: int = 42) -> None:
        self.error_rate = max(0.0, min(1.0, float(error_rate)))
        self.seed = seed

    def _classify(
        self,
        text: str,
        counterparty: str,
        context: Dict[str, Any],
    ) -> Tuple[str, float, str, float]:
        """Return (account_code, confidence, reasoning, gst_rate)."""
        text_lower = text.lower()
        cp_upper = counterparty.upper().strip()

        # 1. Check corrections table first (human learning loop!)
        corrections: List[Dict[str, str]] = context.get("corrections", [])
        for corr in reversed(corrections):
            pat = corr["pattern"].lower().strip()
            if pat and (pat in text_lower or pat in cp_upper.lower()):
                code = corr["account_code"]
                acct = COA_BY_CODE.get(code)
                gst = acct.gst_rate if acct else 0.0
                return (
                    code,
                    0.95,
                    f"Matched learned correction '{corr['pattern']}' -> {code} ({acct.name if acct else code})",
                    gst,
                )

        # 2. Exact counterparty lexicon match
        for lex_cp, (code, label, gst) in COUNTERPARTIES.items():
            if lex_cp in cp_upper or lex_cp.lower() in text_lower:
                return (
                    code,
                    0.95,
                    f"Matched known counterparty {lex_cp} ({label}) -> {code}",
                    gst,
                )

        # 3. Similar past entries (rapidfuzz)
        similar = context.get("similar_entries", [])
        if similar:
            best = similar[0]
            if best.get("score", 0) >= 88 and best.get("primary_account"):
                code = best["primary_account"]
                acct = COA_BY_CODE.get(code)
                gst = acct.gst_rate if acct else 0.0
                return (
                    code,
                    0.90,
                    f"Matched similar historical entry '{best['narration']}' (score {best['score']:.0f}) -> {code}",
                    gst,
                )

        # 4. Keyword dictionary
        for kw, code, gst in KEYWORDS:
            if kw in text_lower:
                # Weak confidence for messy/Tanglish or short ambiguous hits
                is_tanglish = any(w in text_lower for w in ("vangi", "kuduthen", "kattiyachu", "paal", "sambalam", "vaadagai"))
                conf = 0.72 if is_tanglish else 0.85
                return (
                    code,
                    conf,
                    f"Matched keyword '{kw}' -> {code}",
                    gst,
                )

        # 5. Fuzzy counterparty fallback
        best_cp_score = 0.0
        best_cp_code = "5900"
        best_cp_gst = 0.0
        best_cp_name = ""
        if cp_upper:
            for lex_cp, (code, _, gst) in COUNTERPARTIES.items():
                sc = fuzz.token_set_ratio(cp_upper, lex_cp)
                if sc > best_cp_score:
                    best_cp_score = sc
                    best_cp_code = code
                    best_cp_gst = gst
                    best_cp_name = lex_cp
        if best_cp_score >= 80:
            return (
                best_cp_code,
                0.82,
                f"Fuzzy counterparty match '{best_cp_name}' ({best_cp_score:.0f}%) -> {best_cp_code}",
                best_cp_gst,
            )

        # 6. Unknown -> Miscellaneous with low confidence (0.30)
        return (
            "5900",
            0.30,
            "No counterparty or keyword match; defaulting to 5900 Miscellaneous for human review",
            0.0,
        )

    def propose(
        self,
        raw_input: Dict[str, Any],
        context: Dict[str, Any],
        retry_error: Optional[str] = None,
    ) -> JournalProposal:
        source = raw_input.get("source", "MESSAGE")
        txn_date = str(raw_input.get("date", "2026-11-01"))
        gst_rates = context.get("gst_rates", {})

        if source == "BANK":
            narration = str(raw_input.get("narration", ""))
            debit_paise = int(raw_input.get("debit_paise", 0))
            credit_paise = int(raw_input.get("credit_paise", 0))
            chan, direction, counterparty = _parse_bank_narration(narration)
            is_inflow = credit_paise > 0
            total_paise = credit_paise if is_inflow else debit_paise
            payment_mode = "BANK"
            settlement_acct = "1010"

            if chan == "ATM":
                acct_code, conf, reason, tax_rate = (
                    "1000",
                    0.75,  # route ATM withdrawals for quick review or auto if threshold lower
                    "ATM cash withdrawal: Dr Cash (1000), Cr Bank (1010)",
                    0.0,
                )
            else:
                acct_code, conf, reason, tax_rate = self._classify(narration, counterparty, context)

        elif source == "RECEIPT":
            narration = str(raw_input.get("narration", ""))
            total_paise = int(raw_input.get("total_paise", 0))
            counterparty = str(raw_input.get("vendor", ""))
            payment_mode = str(raw_input.get("payment_mode", "BANK"))
            settlement_acct = "1000" if payment_mode == "CASH" else "1010"
            is_inflow = False
            acct_code = str(raw_input.get("account_code", ""))
            if acct_code and acct_code in COA_BY_CODE:
                tax_rate = float(raw_input.get("tax_rate", COA_BY_CODE[acct_code].gst_rate))
                conf = 0.92
                reason = f"Extracted from receipt sidecar for {counterparty} -> {acct_code}"
            else:
                acct_code, conf, reason, tax_rate = self._classify(narration, counterparty, context)

        else:  # MESSAGE
            narration = str(raw_input.get("text", raw_input.get("narration", "")))
            total_paise = _extract_amount_paise_from_text(narration)
            lower = narration.lower()
            is_inflow = any(w in lower for w in ("received", "got from", "collected", "sales"))
            is_cash = "cash" in lower
            payment_mode = "CASH" if is_cash else "BANK"
            settlement_acct = "1000" if is_cash else "1010"

            # Extract simple counterparty token
            counterparty = ""
            m_cp = re.search(r"(?:paid|to|from)\s+([a-zA-Z]+)", lower)
            if m_cp:
                counterparty = m_cp.group(1).upper()

            acct_code, conf, reason, tax_rate = self._classify(narration, counterparty, context)

        # Override GST rate from settings if available
        if acct_code in ("4000", "4100") and "GST_SALES_RATE" in gst_rates:
            tax_rate = float(gst_rates["GST_SALES_RATE"])
        elif acct_code == "5000" and "GST_RAW_RATE" in gst_rates:
            tax_rate = float(gst_rates["GST_RAW_RATE"])
        elif acct_code in ("5200", "5400", "5600", "5700") and "GST_STD_RATE" in gst_rates:
            tax_rate = float(gst_rates["GST_STD_RATE"])

        # Build balanced lines
        lines: List[ProposalLine] = []
        if total_paise <= 0:
            total_paise = 10000  # fallback ₹100 so schema doesn't crash; flagged via low confidence
            conf = min(conf, 0.25)

        if is_inflow:
            # Inflow: Dr Bank/Cash, Cr Income (with optional 2100 GST Output Payable)
            if tax_rate > 0 and acct_code in ("4000", "4100"):
                base_paise = round(total_paise / (1.0 + tax_rate))
                gst_paise = total_paise - base_paise
                lines = [
                    ProposalLine(account_code=settlement_acct, debit_paise=total_paise, credit_paise=0),
                    ProposalLine(account_code=acct_code, debit_paise=0, credit_paise=base_paise),
                    ProposalLine(account_code="2100", debit_paise=0, credit_paise=gst_paise),
                ]
            else:
                lines = [
                    ProposalLine(account_code=settlement_acct, debit_paise=total_paise, credit_paise=0),
                    ProposalLine(account_code=acct_code, debit_paise=0, credit_paise=total_paise),
                ]
                tax_rate = 0.0
        else:
            # Outflow: Dr Expense/Asset/Drawings (with optional 1100 GST Input Credit), Cr Bank/Cash
            if tax_rate > 0 and acct_code not in ("1000", "1010", "3100"):
                base_paise = round(total_paise / (1.0 + tax_rate))
                gst_paise = total_paise - base_paise
                lines = [
                    ProposalLine(account_code=acct_code, debit_paise=base_paise, credit_paise=0),
                    ProposalLine(account_code="1100", debit_paise=gst_paise, credit_paise=0),
                    ProposalLine(account_code=settlement_acct, debit_paise=0, credit_paise=total_paise),
                ]
            else:
                lines = [
                    ProposalLine(account_code=acct_code, debit_paise=total_paise, credit_paise=0),
                    ProposalLine(account_code=settlement_acct, debit_paise=0, credit_paise=total_paise),
                ]
                tax_rate = 0.0

        proposal = JournalProposal(
            date=txn_date,
            narration=narration,
            lines=lines,
            payment_mode=payment_mode,  # type: ignore[arg-type]
            counterparty=counterparty,
            tax_rate=tax_rate,
            confidence=round(conf, 2),
            reasoning=reason,
        )

        # Deterministic error injection
        if self.error_rate > 0.0:
            effective_rate = (
                self.error_rate
                if retry_error is None
                else (1.0 if self.error_rate >= 1.0 else min(0.8, self.error_rate * 3.5))
            )
            salt = "retry" if retry_error else "init"
            digest = hashlib.sha256(f"{self.seed}|{salt}|{txn_date}|{narration}|{total_paise}".encode()).hexdigest()
            roll = int(digest[:8], 16) / 0xFFFFFFFF
            if roll < effective_rate:
                err_rng = random.Random(int(digest[8:16], 16))
                err_type = err_rng.choice(["unbalanced", "bad_account", "wrong_side", "wrong_year"])
                proposal = self._inject_error(proposal, err_type)

        return proposal

    def _inject_error(self, proposal: JournalProposal, err_type: str) -> JournalProposal:
        lines = [l.model_copy() for l in proposal.lines]
        if err_type == "unbalanced":
            if lines[0].debit_paise > 0:
                lines[0].debit_paise += 5000
            else:
                lines[0].credit_paise += 5000
            return proposal.model_copy(
                update={
                    "lines": lines,
                    "injected_error": "unbalanced",
                    "reasoning": proposal.reasoning + " [FAULT: unbalanced]",
                }
            )
        if err_type == "bad_account":
            lines[0].account_code = "9999"
            return proposal.model_copy(
                update={
                    "lines": lines,
                    "injected_error": "bad_account",
                    "reasoning": proposal.reasoning + " [FAULT: nonexistent account 9999]",
                }
            )
        if err_type == "wrong_side":
            # Flip debit and credit on first line -> breaks balance / side
            lines[0].debit_paise, lines[0].credit_paise = lines[0].credit_paise, lines[0].debit_paise
            return proposal.model_copy(
                update={
                    "lines": lines,
                    "injected_error": "wrong_side",
                    "reasoning": proposal.reasoning + " [FAULT: wrong side]",
                }
            )
        # wrong_year -> future date (triggers V5)
        return proposal.model_copy(
            update={
                "date": "2028-01-15",
                "injected_error": "wrong_year",
                "reasoning": proposal.reasoning + " [FAULT: future year 2028]",
            }
        )

    def generate_sql(
        self,
        question: str,
        schema_description: str,
        few_shots: List[Dict[str, str]],
    ) -> str:
        """Implemented in core/askbooks.py intent templates; delegates cleanly."""
        from core.askbooks import mock_generate_sql

        return mock_generate_sql(question)
