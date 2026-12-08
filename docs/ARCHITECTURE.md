# ReceiptBooks AI — Architecture

## Core Principle: AI Proposes, Accounting Rules Dispose

ReceiptBooks AI separates probabilistic classification (AI Agent) from deterministic accounting enforcement (Rules Engine + Append-Only SQLite Ledger + SHA-256 Audit Chain).

```mermaid
flowchart LR
    IN["Inputs: Bank CSV / Owner Messages / P2 Receipts"] --> ING["core/ingest.py\n(Validate & Dedupe)"]
    ING --> AI["core/ai_agent.py\nMock / Gemini / Anthropic"]
    AI -->|"JournalProposal (Pydantic)"| RE["core/rules_engine.py\nDeterministic V1-V9"]
    RE -->|"All Pass (AUTO_POST)"| LED["core/ledger.py\nAppend-Only SQLite + Triggers"]
    RE -->|"REVIEW Flag (QUEUED)"| AQ["core/approval.py\nHuman Review Queue"]
    RE -->|"BLOCK Failure (Retry 1x -> REJECTED)"| AQ
    AQ -->|"Edit + Approve"| CORR["corrections table\n(Learning Loop)"]
    CORR -->|"Context"| AI
    AQ -->|"Approved"| LED
    LED --> AUD["core/audit.py\nSHA-256 Hash Chain"]
    LED --> REC["core/reconcile.py\n(rapidfuzz + linear_sum_assignment)"]
    LED --> STM["core/statements.py & period_close.py"]
    LED --> ANA["core/anomaly.py, variance.py, forecast.py"]
    LED --> ASK["core/askbooks.py\n(Read-Only Views + Authorizer)"]
```

## Non-Negotiable Invariants
1. **Balanced Entries**: Enforced in `core/ledger.py` and again in SQLite trigger `trg_je_balance_on_post`.
2. **Append-Only Ledger**: Enforced by SQLite triggers `trg_je_no_delete`, `trg_jl_no_delete`, `trg_jl_no_update`. Corrections use `reverse_entry()`.
3. **Integer Paise**: All monetary values are stored as `INTEGER` paise (`core/money.py`), displayed in `₹` with Indian digit grouping.
4. **Zero Unvalidated AI Writes**: No AI output reaches `journal_entries` without passing `validate_proposal()`.
5. **Tamper-Evident Audit Chain**: `audit_log` chains `SHA-256(prev_hash + canonical_json)`.
6. **Deterministic Mock Data**: `mock_data/generate.py` uses `SEED=42`.
