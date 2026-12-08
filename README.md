# ReceiptBooks AI

**AI accounting copilot for small businesses** — built for **Brew & Bites Café, Chennai**.

> **Core Principle:** *AI proposes, accounting rules dispose.* An AI agent proposes double-entry journal entries, a deterministic rules engine validates every proposal, and only valid, high-confidence entries auto-post to an append-only SQLite ledger. Everything else routes to a human approval queue.

> **Simulated Mode Notice:** By default, ReceiptBooks AI runs **100% offline with zero API keys** using a deterministic `MockProvider` (`LLM_PROVIDER=mock`) and synthetic data (`SEED=42`). All simulated LLM results, mock data, and generated receipts are explicitly labeled as simulated and must not be interpreted as live LLM model performance.

---

## Quick Start (Offline Demo)

```bash
# 1. Install pinned dependencies
python tasks.py setup

# 2. Seed deterministic demo database (Dec 2025 - Oct 2026 processed; Nov 2026 left raw)
python tasks.py seed

# 3. Run full test suite (65+ pytest tests)
python tasks.py test

# 4. Run evaluation harness (ablation, error-rate sweep, 30-Q benchmark)
python tasks.py eval

# 5. Launch Streamlit UI
python tasks.py run
```

Windows users can run `python tasks.py <cmd>` directly without `make` (a `Makefile` wrapper is also included).

---

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full Mermaid diagram and module breakdown.

- **Ledger (`core/ledger.py`, `core/schema.sql`)**: Append-only SQLite ledger with `INTEGER` paise storage, Indian `₹` formatting (`core/money.py`), database-level balance triggers, and linked `REVERSAL` entries.
- **Audit Chain (`core/audit.py`)**: SHA-256 hash chain over every state change with tamper simulation & verification.
- **Rules Engine (`core/rules_engine.py`)**: Deterministic V1–V9 checks (`BLOCK` vs `REVIEW`).
- **AI Providers (`core/providers/`)**: `MockProvider` (default), `GeminiProvider`, `AnthropicProvider`.
- **Reconciliation (`core/reconcile.py`)**: `rapidfuzz` + `scipy.optimize.linear_sum_assignment` + Bank Reconciliation Statement.
- **Statements & Close (`core/statements.py`, `core/period_close.py`)**: P&L, Balance Sheet, Direct Cash Flow, Ratios, Excel export, monthly depreciation & period lock.
- **Analytics (`core/anomaly.py`, `core/variance.py`, `core/forecast.py`)**: IsolationForest + IQR anomaly detection, budget variance with numeric consistency guard, 90-day SARIMAX/ExponentialSmoothing forecast + what-if simulator.
- **Ask Your Books (`core/askbooks.py`)**: 30 intent templates + read-only SQLite connection with `sqlite3.set_authorizer` allowing only `SELECT` on 4 allowlisted views.

---

## Switching to a Live LLM

1. Copy `.env.example` to `.env`.
2. Set `LLM_PROVIDER=gemini` (or `anthropic`) and provide `LLM_API_KEY=<your-key>`.
3. Install the optional SDK (`pip install google-genai` or `pip install anthropic`).
4. Restart the app or switch provider in **13 · Settings and Demo Controls**.

---

## Known Limitations

- Mock data and `MockProvider` simulate realistic small-business patterns deterministically (`SEED=42`); they do not represent live LLM accuracy on unseen real-world bank feeds.
- GST rates (5% / 18%) are illustrative defaults configurable in Settings, not tax advice.
- P2 receipt image extraction uses sidecar JSON metadata for generated sample receipts in offline mode.
