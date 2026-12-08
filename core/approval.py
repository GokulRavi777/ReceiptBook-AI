"""Human approval queue and corrections learning loop."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.audit import append_audit
from core.db import bump_db_version
from core.ledger import post_entry
from core.rules_engine import validate_proposal
from core.schemas import JournalProposal, ProposalLine, ValidationOutcome


def _extract_learning_pattern(proposal: JournalProposal) -> str:
    """Extract a clean counterparty/narration pattern to store in corrections."""
    if proposal.counterparty and proposal.counterparty.strip():
        return proposal.counterparty.strip().upper()
    narr = proposal.narration.strip()
    m = re.match(r"^(?:UPI|NEFT|POS|CHQ|IMPS)/(?:CR|DR)/(?:\d+/)?([^/]+)", narr.upper())
    if m:
        return m.group(1).strip()
    words = [w for w in re.findall(r"[A-Za-z]{3,}", narr) if w.lower() not in ("paid", "bought", "received", "cash", "for", "from")]
    return " ".join(words[:2]).upper() if words else narr[:30].upper()


def list_pending(conn: sqlite3.Connection, month: Optional[str] = None) -> List[Dict[str, Any]]:
    """List pending approval_queue items with parsed proposal & validation."""
    rows = conn.execute(
        "SELECT * FROM approval_queue WHERE status = 'PENDING' ORDER BY id ASC"
    ).fetchall()
    out: List[Dict[str, Any]] = []
    for r in rows:
        prop = json.loads(r["proposal_json"])
        if month and not str(prop.get("date", "")).startswith(month):
            continue
        val = json.loads(r["validation_json"])
        out.append(
            {
                "id": r["id"],
                "source": r["source"],
                "source_ref": r["source_ref"],
                "status": r["status"],
                "created_at": r["created_at"],
                "proposal": prop,
                "validation": val,
            }
        )
    return out


def approve_item(
    conn: sqlite3.Connection,
    queue_id: int,
    edited_lines: Optional[List[Dict[str, Any]]] = None,
    edited_date: Optional[str] = None,
    edited_narration: Optional[str] = None,
    note: str = "",
    actor: str = "USER",
    reference_date: str = "2026-12-07",
) -> Dict[str, Any]:
    """Approve (with optional inline edits) an approval_queue item, re-run rules, and post."""
    row = conn.execute("SELECT * FROM approval_queue WHERE id = ?", (queue_id,)).fetchone()
    if row is None:
        raise ValueError(f"Approval queue item #{queue_id} not found.")
    if row["status"] != "PENDING":
        raise ValueError(f"Item #{queue_id} already resolved with status {row['status']}.")

    proposal = JournalProposal.model_validate_json(row["proposal_json"])
    was_edited = False

    if edited_date and edited_date != proposal.date:
        proposal = proposal.model_copy(update={"date": edited_date})
        was_edited = True
    if edited_narration and edited_narration != proposal.narration:
        proposal = proposal.model_copy(update={"narration": edited_narration})
        was_edited = True
    if edited_lines is not None:
        new_lines = [ProposalLine(**l) for l in edited_lines]
        proposal = proposal.model_copy(update={"lines": new_lines, "tax_rate": 0.0})
        was_edited = True

    outcome = validate_proposal(
        conn,
        proposal,
        source_hash=row["source_ref"],
        reference_date=reference_date,
    )
    if outcome.block_failures:
        msgs = [f"{r.rule}: {r.message}" for r in outcome.results if not r.passed and r.severity == "BLOCK"]
        raise ValueError("Cannot approve; BLOCK rule failures remain: " + "; ".join(msgs))

    entry_id = post_entry(
        conn,
        entry_date=proposal.date,
        narration=proposal.narration,
        lines=[l.model_dump() for l in proposal.lines],
        source=row["source"],
        source_ref=row["source_ref"],
        confidence=proposal.confidence,
        ai_reasoning=proposal.reasoning,
        created_by=actor,
        rule_results_json=json.dumps([r.model_dump() for r in outcome.results]),
        commit=False,
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    new_status = "EDITED" if was_edited else "APPROVED"
    conn.execute(
        """
        UPDATE approval_queue
        SET status = ?, proposal_json = ?, validation_json = ?, reviewer_note = ?, resolved_at = ?
        WHERE id = ?
        """,
        (new_status, proposal.model_dump_json(), outcome.model_dump_json(), note, now_iso, queue_id),
    )

    learned_pattern: Optional[str] = None
    learned_account: Optional[str] = None
    if was_edited:
        pattern = _extract_learning_pattern(proposal)
        # Pick primary non-cash, non-tax account from edited lines
        primary = next(
            (l.account_code for l in proposal.lines if l.account_code not in ("1000", "1010", "1100", "2100")),
            proposal.lines[0].account_code,
        )
        conn.execute(
            "INSERT INTO corrections (pattern, account_code, created_at) VALUES (?, ?, ?)",
            (pattern, primary, now_iso),
        )
        learned_pattern = pattern
        learned_account = primary

    append_audit(
        conn,
        actor=actor,
        action=f"QUEUE_{new_status}",
        entity="approval_queue",
        entity_id=queue_id,
        payload={
            "entry_id": entry_id,
            "note": note,
            "learned_pattern": learned_pattern,
            "learned_account": learned_account,
        },
        ts=now_iso,
    )
    bump_db_version(conn)
    conn.commit()
    return {
        "queue_id": queue_id,
        "entry_id": entry_id,
        "status": new_status,
        "learned_pattern": learned_pattern,
        "learned_account": learned_account,
    }


def reject_item(
    conn: sqlite3.Connection,
    queue_id: int,
    note: str = "Rejected by reviewer",
    actor: str = "USER",
) -> None:
    """Reject a pending approval_queue item with an audit record."""
    row = conn.execute("SELECT status FROM approval_queue WHERE id = ?", (queue_id,)).fetchone()
    if row is None:
        raise ValueError(f"Item #{queue_id} not found.")
    if row["status"] != "PENDING":
        raise ValueError(f"Item #{queue_id} is not PENDING.")

    now_iso = datetime.now(timezone.utc).isoformat()
    conn.execute(
        "UPDATE approval_queue SET status = 'REJECTED', reviewer_note = ?, resolved_at = ? WHERE id = ?",
        (note, now_iso, queue_id),
    )
    append_audit(
        conn,
        actor=actor,
        action="QUEUE_REJECTED",
        entity="approval_queue",
        entity_id=queue_id,
        payload={"note": note},
        ts=now_iso,
    )
    bump_db_version(conn)
    conn.commit()


def bulk_approve_low_risk(conn: sqlite3.Connection, actor: str = "USER") -> Dict[str, Any]:
    """Bulk-approve PENDING items flagged only for low-risk reasons (no BLOCK, no V6 duplicate, no V9 outlier)."""
    pending = list_pending(conn)
    approved_ids: List[int] = []
    skipped_ids: List[int] = []

    for item in pending:
        val = ValidationOutcome.model_validate(item["validation"])
        if val.block_failures or "V6" in val.review_flags or "V9" in val.review_flags:
            skipped_ids.append(item["id"])
            continue
        approve_item(conn, item["id"], note="Bulk-approved (low-risk)", actor=actor)
        approved_ids.append(item["id"])

    return {"approved_count": len(approved_ids), "approved_ids": approved_ids, "skipped_count": len(skipped_ids)}
