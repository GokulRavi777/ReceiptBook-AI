"""AI agent orchestrator: provider selection, context building, and proposal generation."""

from __future__ import annotations

import os
import sqlite3
from typing import Any, Dict, List, Optional

from rapidfuzz import fuzz, process

from core.coa import get_coa_summary
from core.db import get_setting
from core.providers.anthropic import AnthropicProvider
from core.providers.base import BaseLLMProvider
from core.providers.gemini import GeminiProvider
from core.providers.mock import MockProvider
from core.schemas import JournalProposal


def get_provider(
    conn: Optional[sqlite3.Connection] = None,
    provider_name: Optional[str] = None,
    error_rate: Optional[float] = None,
) -> BaseLLMProvider:
    """Instantiate the configured LLM provider (defaults to MockProvider)."""
    if provider_name is None:
        if conn is not None:
            provider_name = get_setting(conn, "LLM_PROVIDER", "mock") or "mock"
        else:
            provider_name = os.getenv("LLM_PROVIDER", "mock")
    provider_name = provider_name.lower().strip()

    if error_rate is None:
        if conn is not None:
            error_rate = float(get_setting(conn, "MOCK_LLM_ERROR_RATE", "0.0") or "0.0")
        else:
            error_rate = float(os.getenv("MOCK_LLM_ERROR_RATE", "0.0"))

    if provider_name == "gemini":
        return GeminiProvider()
    if provider_name == "anthropic":
        return AnthropicProvider()
    return MockProvider(error_rate=error_rate)


def build_context(conn: sqlite3.Connection, narration: str) -> Dict[str, Any]:
    """Assemble COA, top-20 similar past entries (rapidfuzz), corrections, and GST rates."""
    # Fetch recent distinct narrations and their primary non-cash/non-tax account
    rows = conn.execute(
        """
        SELECT entry_id AS id, narration, account_code
        FROM ledger
        WHERE status = 'POSTED'
          AND account_code NOT IN ('1000', '1010', '1100', '2100')
        ORDER BY id DESC
        LIMIT 300
        """
    ).fetchall()

    similar_entries: List[Dict[str, Any]] = []
    if rows and narration.strip():
        choices = {i: r["narration"] for i, r in enumerate(rows)}
        matches = process.extract(narration, choices, scorer=fuzz.token_set_ratio, limit=20)
        for matched_text, score, idx in matches:
            similar_entries.append(
                {
                    "entry_id": rows[idx]["id"],
                    "narration": matched_text,
                    "primary_account": rows[idx]["account_code"],
                    "score": float(score),
                }
            )

    corr_rows = conn.execute(
        "SELECT pattern, account_code FROM corrections ORDER BY id ASC"
    ).fetchall()
    corrections = [{"pattern": r["pattern"], "account_code": r["account_code"]} for r in corr_rows]

    gst_rates = {
        "GST_SALES_RATE": float(get_setting(conn, "GST_SALES_RATE", "0.05") or "0.05"),
        "GST_RAW_RATE": float(get_setting(conn, "GST_RAW_RATE", "0.05") or "0.05"),
        "GST_STD_RATE": float(get_setting(conn, "GST_STD_RATE", "0.18") or "0.18"),
    }

    return {
        "coa": get_coa_summary(),
        "similar_entries": similar_entries,
        "corrections": corrections,
        "gst_rates": gst_rates,
    }


def propose_entry(
    conn: sqlite3.Connection,
    raw_input: Dict[str, Any],
    provider: Optional[BaseLLMProvider] = None,
    retry_error: Optional[str] = None,
) -> JournalProposal:
    """Build context and invoke provider.propose()."""
    prov = provider or get_provider(conn)
    narr = str(raw_input.get("narration") or raw_input.get("text") or "")
    ctx = build_context(conn, narr)
    return prov.propose(raw_input, ctx, retry_error=retry_error)
