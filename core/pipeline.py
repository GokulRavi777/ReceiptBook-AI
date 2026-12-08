"""Main transaction processing pipeline: AI propose -> Rules validate -> Post or Queue."""

from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.ai_agent import get_provider, propose_entry
from core.audit import append_audit
from core.db import bump_db_version
from core.ledger import post_entry
from core.providers.base import BaseLLMProvider
from core.rules_engine import validate_proposal


def process(
    conn: sqlite3.Connection,
    items: List[Dict[str, Any]],
    provider: Optional[BaseLLMProvider] = None,
    reference_date: str = "2026-12-07",
    confidence_threshold: Optional[float] = None,
) -> Dict[str, Any]:
    """Run propose -> validate -> AUTO_POST or approval_queue for a batch of items."""
    t0 = time.perf_counter()
    prov = provider or get_provider(conn)

    counts = {"auto_posted": 0, "queued": 0, "rejected": 0, "total": len(items)}
    decisions: List[Dict[str, Any]] = []

    for item in items:
        source = item.get("source", "MESSAGE")
        source_ref = item.get("source_ref")
        proposal = propose_entry(conn, item, provider=prov)
        outcome = validate_proposal(
            conn,
            proposal,
            source_hash=source_ref,
            reference_date=reference_date,
            confidence_threshold=confidence_threshold,
        )

        # Retry once on BLOCK failure with error text
        if outcome.decision == "REJECTED":
            err_text = "; ".join(
                f"{r.rule}: {r.message}" for r in outcome.results if not r.passed and r.severity == "BLOCK"
            )
            proposal_retry = propose_entry(conn, item, provider=prov, retry_error=err_text)
            outcome_retry = validate_proposal(
                conn,
                proposal_retry,
                source_hash=source_ref,
                reference_date=reference_date,
                confidence_threshold=confidence_threshold,
            )
            proposal = proposal_retry
            outcome = outcome_retry

        rule_results_json = json.dumps([r.model_dump() for r in outcome.results])
        entry_id: Optional[int] = None
        queue_id: Optional[int] = None

        if outcome.decision == "AUTO_POST":
            entry_id = post_entry(
                conn,
                entry_date=proposal.date,
                narration=proposal.narration,
                lines=[l.model_dump() for l in proposal.lines],
                source=source,
                source_ref=source_ref,
                confidence=proposal.confidence,
                ai_reasoning=proposal.reasoning,
                created_by="AI",
                rule_results_json=rule_results_json,
                commit=False,
            )
            if source == "BANK" and item.get("bank_line_id"):
                conn.execute(
                    """
                    UPDATE bank_statement_lines
                    SET status = 'MATCHED', matched_entry_id = ?, match_score = 1.0
                    WHERE id = ?
                    """,
                    (entry_id, item["bank_line_id"]),
                )
            counts["auto_posted"] += 1
        else:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = conn.execute(
                """
                INSERT INTO approval_queue
                (source, source_ref, proposal_json, validation_json, status, created_at)
                VALUES (?, ?, ?, ?, 'PENDING', ?)
                """,
                (
                    source,
                    source_ref,
                    proposal.model_dump_json(),
                    outcome.model_dump_json(),
                    now_iso,
                ),
            )
            queue_id = int(cur.lastrowid)
            append_audit(
                conn,
                actor="SYSTEM",
                action=f"QUEUE_{outcome.decision}",
                entity="approval_queue",
                entity_id=queue_id,
                payload={"source": source, "source_ref": source_ref, "decision": outcome.decision},
                ts=now_iso,
            )
            if outcome.decision == "QUEUED":
                counts["queued"] += 1
            else:
                counts["rejected"] += 1

        decisions.append(
            {
                "source": source,
                "source_ref": source_ref,
                "date": proposal.date,
                "narration": proposal.narration,
                "decision": outcome.decision,
                "confidence": proposal.confidence,
                "entry_id": entry_id,
                "queue_id": queue_id,
                "proposal": proposal.model_dump(),
                "results": [r.model_dump() for r in outcome.results],
            }
        )

    bump_db_version(conn)
    conn.commit()
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "counts": counts,
        "elapsed_ms": elapsed_ms,
        "decisions": decisions,
    }
