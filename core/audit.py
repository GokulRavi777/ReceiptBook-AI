"""Tamper-evident SHA-256 hash-chain audit log."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, Optional

GENESIS_HASH = "0" * 64


def _canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_audit_hash(
    prev_hash: str,
    ts: str,
    actor: str,
    action: str,
    entity: str,
    entity_id: str,
    payload_obj: Any,
) -> str:
    """Compute SHA-256(prev_hash + canonical JSON of fields)."""
    body = _canonical_json(
        {
            "ts": ts,
            "actor": actor,
            "action": action,
            "entity": entity,
            "entity_id": str(entity_id),
            "payload": payload_obj,
        }
    )
    digest = hashlib.sha256((prev_hash + body).encode("utf-8")).hexdigest()
    return digest


def append_audit(
    conn: sqlite3.Connection,
    actor: str,
    action: str,
    entity: str,
    entity_id: Any,
    payload: Dict[str, Any],
    ts: Optional[str] = None,
) -> int:
    """Append a tamper-evident record to audit_log within the current transaction."""
    if ts is None:
        ts = datetime.now(timezone.utc).isoformat()

    last = conn.execute("SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1").fetchone()
    prev_hash = last["hash"] if last else GENESIS_HASH

    payload_json = _canonical_json(payload)
    row_hash = compute_audit_hash(
        prev_hash=prev_hash,
        ts=ts,
        actor=actor,
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        payload_obj=payload,
    )

    cur = conn.execute(
        """
        INSERT INTO audit_log (ts, actor, action, entity, entity_id, payload_json, prev_hash, hash)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (ts, actor, action, entity, str(entity_id), payload_json, prev_hash, row_hash),
    )
    return int(cur.lastrowid)


def verify_chain(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Verify the entire audit_log hash chain. Returns first broken row id if tampered."""
    rows = conn.execute(
        "SELECT id, ts, actor, action, entity, entity_id, payload_json, prev_hash, hash "
        "FROM audit_log ORDER BY id ASC"
    ).fetchall()

    expected_prev = GENESIS_HASH
    for row in rows:
        if row["prev_hash"] != expected_prev:
            return {
                "valid": False,
                "total": len(rows),
                "broken_id": row["id"],
                "reason": f"prev_hash mismatch at id={row['id']}",
            }
        try:
            payload_obj = json.loads(row["payload_json"])
        except json.JSONDecodeError:
            return {
                "valid": False,
                "total": len(rows),
                "broken_id": row["id"],
                "reason": f"corrupt payload_json at id={row['id']}",
            }
        expected_hash = compute_audit_hash(
            prev_hash=row["prev_hash"],
            ts=row["ts"],
            actor=row["actor"],
            action=row["action"],
            entity=row["entity"],
            entity_id=row["entity_id"],
            payload_obj=payload_obj,
        )
        if row["hash"] != expected_hash:
            return {
                "valid": False,
                "total": len(rows),
                "broken_id": row["id"],
                "reason": f"hash mismatch at id={row['id']} (row data modified)",
            }
        expected_prev = row["hash"]

    return {"valid": True, "total": len(rows), "broken_id": None, "reason": None}


def simulate_tamper(conn: sqlite3.Connection) -> Dict[str, Any]:
    """Demo helper: tamper with one audit_log row while backing up original payload."""
    existing_backup = conn.execute(
        "SELECT value FROM settings WHERE key = '_tamper_backup'"
    ).fetchone()
    if existing_backup:
        info = json.loads(existing_backup["value"])
        return {"tampered_id": info["id"], "already_tampered": True}

    rows = conn.execute("SELECT id, payload_json FROM audit_log ORDER BY id ASC").fetchall()
    if not rows:
        raise ValueError("No audit_log rows to tamper with.")

    target = rows[len(rows) // 2]
    backup = {"id": target["id"], "payload_json": target["payload_json"]}
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('_tamper_backup', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (json.dumps(backup),),
    )

    try:
        payload = json.loads(target["payload_json"])
    except json.JSONDecodeError:
        payload = {"raw": target["payload_json"]}
    payload["_tampered_demo"] = True
    tampered_json = _canonical_json(payload)

    conn.execute(
        "UPDATE audit_log SET payload_json = ? WHERE id = ?",
        (tampered_json, target["id"]),
    )
    conn.commit()
    return {"tampered_id": target["id"], "already_tampered": False}


def restore_tamper(conn: sqlite3.Connection) -> bool:
    """Restore the tampered audit_log row from backup."""
    row = conn.execute("SELECT value FROM settings WHERE key = '_tamper_backup'").fetchone()
    if not row:
        return False
    backup = json.loads(row["value"])
    conn.execute(
        "UPDATE audit_log SET payload_json = ? WHERE id = ?",
        (backup["payload_json"], backup["id"]),
    )
    conn.execute("DELETE FROM settings WHERE key = '_tamper_backup'")
    conn.commit()
    return True
