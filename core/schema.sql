-- ReceiptBooks AI SQLite Schema
-- Unified `ledger` table for all double-entry transactions.
-- All monetary amounts are stored strictly as INTEGER paise.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS accounts (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL,
    normal_side TEXT NOT NULL CHECK (normal_side IN ('DEBIT', 'CREDIT')),
    cash_flow_class TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS periods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL UNIQUE, -- YYYY-MM
    status TEXT NOT NULL CHECK (status IN ('OPEN', 'CLOSED'))
);

CREATE TABLE IF NOT EXISTS ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_id INTEGER NOT NULL,
    entry_date TEXT NOT NULL, -- YYYY-MM-DD
    narration TEXT NOT NULL,
    account_code TEXT NOT NULL REFERENCES accounts(code),
    debit_paise INTEGER NOT NULL DEFAULT 0 CHECK (debit_paise >= 0),
    credit_paise INTEGER NOT NULL DEFAULT 0 CHECK (credit_paise >= 0),
    source TEXT NOT NULL CHECK (source IN ('MESSAGE', 'BANK', 'RECEIPT', 'MANUAL', 'ADJUSTMENT', 'REVERSAL')),
    source_ref TEXT,
    status TEXT NOT NULL CHECK (status IN ('DRAFT', 'POSTED', 'REVERSED')),
    confidence REAL,
    ai_reasoning TEXT,
    reverses_entry_id INTEGER,
    created_by TEXT NOT NULL CHECK (created_by IN ('AI', 'USER', 'SYSTEM')),
    created_at TEXT NOT NULL,
    rule_results_json TEXT,
    CHECK ((debit_paise > 0 AND credit_paise = 0) OR (credit_paise > 0 AND debit_paise = 0))
);

CREATE INDEX IF NOT EXISTS idx_ledger_entry_id ON ledger(entry_id);
CREATE INDEX IF NOT EXISTS idx_ledger_date ON ledger(entry_date);
CREATE INDEX IF NOT EXISTS idx_ledger_status ON ledger(status);
CREATE INDEX IF NOT EXISTS idx_ledger_account ON ledger(account_code);
CREATE INDEX IF NOT EXISTS idx_ledger_source_ref ON ledger(source_ref);

-- Database-level invariant: balanced entry check at posting time
CREATE TRIGGER IF NOT EXISTS trg_ledger_balance_on_post
BEFORE UPDATE OF status ON ledger
WHEN NEW.status = 'POSTED'
BEGIN
    SELECT RAISE(ABORT, 'DB_INVARIANT_ERROR: Entry must have at least 2 lines')
    WHERE (SELECT COUNT(*) FROM ledger WHERE entry_id = NEW.entry_id) < 2;

    SELECT RAISE(ABORT, 'DB_INVARIANT_ERROR: Debits must equal credits at posting time')
    WHERE (
        SELECT COALESCE(SUM(debit_paise), 0) - COALESCE(SUM(credit_paise), 0)
        FROM ledger
        WHERE entry_id = NEW.entry_id
    ) != 0;
END;

-- Database-level invariant: append-only ledger (no deletes; posted rows only allow status -> REVERSED)
CREATE TRIGGER IF NOT EXISTS trg_ledger_no_delete
BEFORE DELETE ON ledger
BEGIN
    SELECT RAISE(ABORT, 'DB_INVARIANT_ERROR: Ledger is append-only; rows cannot be deleted');
END;

CREATE TRIGGER IF NOT EXISTS trg_ledger_no_field_update
BEFORE UPDATE ON ledger
WHEN OLD.status != 'DRAFT'
  AND NOT (
      OLD.status = 'POSTED'
      AND NEW.status = 'REVERSED'
      AND OLD.entry_id = NEW.entry_id
      AND OLD.entry_date = NEW.entry_date
      AND OLD.narration = NEW.narration
      AND OLD.account_code = NEW.account_code
      AND OLD.debit_paise = NEW.debit_paise
      AND OLD.credit_paise = NEW.credit_paise
  )
BEGIN
    SELECT RAISE(ABORT, 'DB_INVARIANT_ERROR: Ledger is append-only; posted rows cannot be modified');
END;

CREATE TABLE IF NOT EXISTS bank_statement_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_date TEXT NOT NULL,
    narration TEXT NOT NULL,
    debit_paise INTEGER NOT NULL DEFAULT 0,
    credit_paise INTEGER NOT NULL DEFAULT 0,
    balance_paise INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL CHECK (status IN ('UNMATCHED', 'MATCHED', 'SUGGESTED', 'IGNORED')),
    matched_entry_id INTEGER,
    match_score REAL,
    import_hash TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS approval_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    source_ref TEXT,
    proposal_json TEXT NOT NULL,
    validation_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDING', 'APPROVED', 'EDITED', 'REJECTED')),
    reviewer_note TEXT,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,
    account_code TEXT NOT NULL REFERENCES accounts(code),
    amount_paise INTEGER NOT NULL,
    UNIQUE(month, account_code)
);

CREATE TABLE IF NOT EXISTS corrections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pattern TEXT NOT NULL,
    account_code TEXT NOT NULL REFERENCES accounts(code),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ground_truth (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    txn_ref TEXT NOT NULL UNIQUE,
    expected_debit_account TEXT NOT NULL,
    expected_credit_account TEXT NOT NULL,
    expected_amount_paise INTEGER NOT NULL,
    anomaly_type TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    error_rate REAL NOT NULL,
    results_json TEXT NOT NULL
);

-- Read-only views for Ask Your Books
CREATE VIEW IF NOT EXISTS v_ledger AS
SELECT
    l.entry_id,
    l.entry_date,
    l.narration,
    l.account_code,
    a.name AS account_name,
    a.type AS account_type,
    l.debit_paise,
    l.credit_paise,
    l.source,
    l.status AS entry_status
FROM ledger l
JOIN accounts a ON l.account_code = a.code
WHERE l.status IN ('POSTED', 'REVERSED');

CREATE VIEW IF NOT EXISTS v_monthly_pnl AS
SELECT
    substr(l.entry_date, 1, 7) AS month,
    a.code AS account_code,
    a.name AS account_name,
    a.type AS account_type,
    SUM(l.credit_paise - l.debit_paise) AS net_credit_paise,
    SUM(l.debit_paise - l.credit_paise) AS net_debit_paise
FROM ledger l
JOIN accounts a ON l.account_code = a.code
WHERE l.status IN ('POSTED', 'REVERSED')
  AND a.type IN ('Income', 'Expense')
GROUP BY substr(l.entry_date, 1, 7), a.code, a.name, a.type;

CREATE VIEW IF NOT EXISTS v_bank_lines AS
SELECT
    id,
    txn_date,
    narration,
    debit_paise,
    credit_paise,
    balance_paise,
    status,
    matched_entry_id,
    match_score
FROM bank_statement_lines;

CREATE VIEW IF NOT EXISTS v_budget_vs_actual AS
SELECT
    b.month,
    b.account_code,
    a.name AS account_name,
    b.amount_paise AS budget_paise,
    COALESCE(SUM(l.debit_paise - l.credit_paise), 0) AS actual_paise,
    COALESCE(SUM(l.debit_paise - l.credit_paise), 0) - b.amount_paise AS variance_paise
FROM budgets b
JOIN accounts a ON b.account_code = a.code
LEFT JOIN ledger l ON l.account_code = b.account_code
    AND l.status IN ('POSTED', 'REVERSED')
    AND substr(l.entry_date, 1, 7) = b.month
GROUP BY b.month, b.account_code, a.name, b.amount_paise;
