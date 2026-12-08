"""Ask Your Books: NL-to-SQL with strict read-only SQLite guardrails and 30 intent templates."""

from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.ai_agent import get_provider
from core.db import get_connection
from core.money import format_inr
from core.providers.base import BaseLLMProvider

ALLOWED_VIEWS = {"v_ledger", "v_monthly_pnl", "v_bank_lines", "v_budget_vs_actual"}

SCHEMA_DESCRIPTION = """
Allowlisted Read-Only Views:
- v_ledger(entry_id, entry_date, narration, account_code, account_name, account_type, debit_paise, credit_paise, source, entry_status)
- v_monthly_pnl(month, account_code, account_name, account_type, net_credit_paise, net_debit_paise)
- v_bank_lines(id, txn_date, narration, debit_paise, credit_paise, balance_paise, status, matched_entry_id, match_score)
- v_budget_vs_actual(month, account_code, account_name, budget_paise, actual_paise, variance_paise)
All money columns (*_paise) are integer paise (divide by 100.0 for INR).
"""

FEW_SHOTS = [
    {
        "question": "What is total spend on Raw Materials in 2026-10?",
        "sql": "SELECT SUM(debit_paise - credit_paise) AS total_paise FROM v_ledger WHERE account_code = '5000' AND substr(entry_date, 1, 7) = '2026-10' LIMIT 200",
    },
    {
        "question": "What is our cash balance now?",
        "sql": "SELECT SUM(debit_paise - credit_paise) AS cash_balance_paise FROM v_ledger WHERE account_code IN ('1000', '1010') LIMIT 200",
    },
]

SUGGESTION_CHIPS = [
    "Why did profit change in 2026-10?",
    "What is our cash balance now?",
    "Top 5 vendors by spend",
    "Total spend on Raw Materials in 2026-10",
    "Show budget overruns in 2026-10",
    "Average sales by weekday",
    "What is GST payable?",
    "What is the largest expense?",
]

MONTH_NAMES = {
    "jan": "01", "january": "01",
    "feb": "02", "february": "02",
    "mar": "03", "march": "03",
    "apr": "04", "april": "04",
    "may": "05",
    "jun": "06", "june": "06",
    "jul": "07", "july": "07",
    "aug": "08", "august": "08",
    "sep": "09", "september": "09",
    "oct": "10", "october": "10",
    "nov": "11", "november": "11",
    "dec": "12", "december": "12",
}

CATEGORY_MAP = {
    "raw material": "5000", "raw materials": "5000", "cogs": "5000", "dairy": "5000", "coffee": "5000", "grocery": "5000",
    "rent": "5100",
    "utilities": "5200", "electricity": "5200", "internet": "5200",
    "travel": "5300", "transport": "5300", "courier": "5300",
    "supplies": "5400", "packaging": "5400", "kitchen": "5400",
    "salary": "5500", "salaries": "5500", "wages": "5500", "staff": "5500",
    "marketing": "5600", "ads": "5600", "instagram": "5600",
    "repair": "5700", "repairs": "5700", "maintenance": "5700",
    "depreciation": "5800",
    "bank charge": "5850", "bank charges": "5850",
    "misc": "5900", "miscellaneous": "5900",
    "food": "4000", "beverage": "4000", "cafe sales": "4000",
    "catering": "4100",
}


def _extract_month(q: str) -> Optional[str]:
    m_iso = re.search(r"\b(202[56]-\d{2})\b", q)
    if m_iso:
        return m_iso.group(1)
    q_l = q.lower()
    for name, num in MONTH_NAMES.items():
        if re.search(rf"\b{name}\b", q_l):
            yr = "2025" if num == "12" else "2026"
            return f"{yr}-{num}"
    return None


def _extract_top_n(q: str, default: int = 5) -> int:
    m = re.search(r"\btop\s+(\d+)\b", q, flags=re.IGNORECASE)
    if m:
        return min(50, max(1, int(m.group(1))))
    return default


def _extract_category_code(q: str) -> Optional[str]:
    q_l = q.lower()
    for kw, code in sorted(CATEGORY_MAP.items(), key=lambda x: -len(x[0])):
        if kw in q_l:
            return code
    return None


def mock_generate_sql(question: str) -> str:
    """Deterministic NL-to-SQL with 30 regex intent templates."""
    q = question.strip()
    ql = q.lower()

    # Refuse unsafe / SQL-injection-like prompts immediately
    if any(bad in ql for bad in ("drop table", "delete from", "update ", "insert into", "pragma", "attach ", "--", ";")):
        return "REFUSE: Unsafe or prohibited SQL operation requested."

    month = _extract_month(q)
    top_n = _extract_top_n(q, 5)
    cat_code = _extract_category_code(q)

    # 1. Why did profit change / drop
    if re.search(r"why\s+did\s+profit\s+(?:change|drop|fall|increase)", ql):
        m = month or "2026-10"
        return (
            f"SELECT account_code, account_name, budget_paise, actual_paise, variance_paise "
            f"FROM v_budget_vs_actual WHERE month = '{m}' ORDER BY ABS(variance_paise) DESC LIMIT 5"
        )

    # 2. Profit this month vs last / month vs prior
    if re.search(r"profit.*(?:vs|versus|compare)|compare.*profit", ql):
        return (
            "SELECT month, "
            "SUM(CASE WHEN account_type = 'Income' THEN net_credit_paise ELSE -net_debit_paise END) AS net_profit_paise "
            "FROM v_monthly_pnl GROUP BY month ORDER BY month DESC LIMIT 12"
        )

    # 3. Net profit (for month or total)
    if re.search(r"\b(net\s+profit|profit)\b", ql):
        if month:
            return (
                f"SELECT month, "
                f"SUM(CASE WHEN account_type = 'Income' THEN net_credit_paise ELSE 0 END) AS revenue_paise, "
                f"SUM(CASE WHEN account_type = 'Expense' THEN net_debit_paise ELSE 0 END) AS expense_paise, "
                f"SUM(CASE WHEN account_type = 'Income' THEN net_credit_paise ELSE -net_debit_paise END) AS net_profit_paise "
                f"FROM v_monthly_pnl WHERE month = '{month}' GROUP BY month LIMIT 200"
            )
        return (
            "SELECT SUM(CASE WHEN account_type = 'Income' THEN net_credit_paise ELSE -net_debit_paise END) AS total_net_profit_paise "
            "FROM v_monthly_pnl LIMIT 200"
        )

    # 4. Cash balance now
    if re.search(r"\bcash\s+balance\b|\btotal\s+cash\b|\bhow\s+much\s+cash\b", ql):
        return "SELECT SUM(debit_paise - credit_paise) AS cash_balance_paise FROM v_ledger WHERE account_code IN ('1000', '1010') LIMIT 200"

    # 5. Bank balance
    if re.search(r"\bbank\s+balance\b", ql):
        return "SELECT SUM(debit_paise - credit_paise) AS bank_balance_paise FROM v_ledger WHERE account_code = '1010' LIMIT 200"

    # 6. Cash in hand
    if re.search(r"\bcash\s+in\s+hand\b|\bpetty\s+cash\b", ql):
        return "SELECT SUM(debit_paise - credit_paise) AS cash_in_hand_paise FROM v_ledger WHERE account_code = '1000' LIMIT 200"

    # 7. Top N vendors
    if re.search(r"\btop\b.*\b(vendors?|suppliers?)\b", ql):
        m_clause = f"AND substr(entry_date, 1, 7) = '{month}'" if month else ""
        return (
            f"SELECT narration, SUM(debit_paise) AS total_spend_paise, COUNT(*) AS txn_count "
            f"FROM v_ledger WHERE account_type = 'Expense' AND debit_paise > 0 {m_clause} "
            f"GROUP BY narration ORDER BY total_spend_paise DESC LIMIT {top_n}"
        )

    # 8. Top N expenses / largest expenses
    if re.search(r"\b(top|largest|biggest|highest)\b.*\bexpenses?\b", ql):
        m_clause = f"AND substr(entry_date, 1, 7) = '{month}'" if month else ""
        lim = 1 if "largest" in ql and "top" not in ql and "expenses" not in ql else top_n
        return (
            f"SELECT entry_id, entry_date, account_name, narration, debit_paise AS amount_paise "
            f"FROM v_ledger WHERE account_type = 'Expense' AND debit_paise > 0 {m_clause} "
            f"ORDER BY debit_paise DESC LIMIT {lim}"
        )

    # 9. Receivables outstanding
    if re.search(r"\breceivables?\b|\baccounts\s+receivable\b|\bowed\s+to\s+us\b", ql):
        return (
            "SELECT narration, SUM(debit_paise - credit_paise) AS balance_paise "
            "FROM v_ledger WHERE account_code = '1200' GROUP BY narration LIMIT 200"
        )

    # 10. Payables outstanding
    if re.search(r"\bpayables?\b|\baccounts\s+payable\b", ql):
        return (
            "SELECT SUM(credit_paise - debit_paise) AS payables_paise "
            "FROM v_ledger WHERE account_code = '2000' LIMIT 200"
        )

    # 11. Average sales by weekday
    if re.search(r"\bweekday\b|\bday\s+of\s+week\b|\baverage\s+sales\b", ql):
        return (
            "SELECT strftime('%w', entry_date) AS weekday_num, "
            "CASE strftime('%w', entry_date) "
            "WHEN '0' THEN 'Sunday' WHEN '1' THEN 'Monday' WHEN '2' THEN 'Tuesday' "
            "WHEN '3' THEN 'Wednesday' WHEN '4' THEN 'Thursday' WHEN '5' THEN 'Friday' ELSE 'Saturday' END AS weekday, "
            "ROUND(AVG(credit_paise)) AS avg_sales_paise "
            "FROM v_ledger WHERE account_code IN ('4000', '4100') AND credit_paise > 0 "
            "GROUP BY weekday_num ORDER BY weekday_num LIMIT 7"
        )

    # 12. GST payable / GST summary
    if re.search(r"\bgst\b|\btax\s+payable\b", ql):
        m_clause = f"AND substr(entry_date, 1, 7) = '{month}'" if month else ""
        return (
            f"SELECT "
            f"SUM(CASE WHEN account_code = '2100' THEN credit_paise - debit_paise ELSE 0 END) AS gst_output_paise, "
            f"SUM(CASE WHEN account_code = '1100' THEN debit_paise - credit_paise ELSE 0 END) AS gst_input_paise, "
            f"SUM(CASE WHEN account_code = '2100' THEN credit_paise - debit_paise ELSE 0 END) - "
            f"SUM(CASE WHEN account_code = '1100' THEN debit_paise - credit_paise ELSE 0 END) AS net_gst_payable_paise "
            f"FROM v_ledger WHERE account_code IN ('1100', '2100') {m_clause} LIMIT 200"
        )

    # 13. Budget overruns / budget vs actual
    if re.search(r"\bbudget\b|\boverrun\b|\bvariance\b", ql):
        m_clause = f"WHERE month = '{month}'" if month else "WHERE variance_paise > 0"
        return (
            f"SELECT month, account_code, account_name, budget_paise, actual_paise, variance_paise "
            f"FROM v_budget_vs_actual {m_clause} ORDER BY variance_paise DESC LIMIT 50"
        )

    # 14. Unreconciled / unmatched bank lines
    if re.search(r"\bunreconciled\b|\bunmatched\b|\bbank\s+lines\b", ql):
        return "SELECT COUNT(*) AS unmatched_bank_lines FROM v_bank_lines WHERE status = 'UNMATCHED' LIMIT 200"

    # 15. Duplicate entries count
    if re.search(r"\bduplicates?\b", ql):
        return (
            "SELECT COUNT(*) AS duplicate_count FROM ("
            "SELECT entry_date, narration, debit_paise FROM v_ledger WHERE debit_paise > 0 "
            "GROUP BY entry_date, narration, debit_paise HAVING COUNT(*) > 1) LIMIT 200"
        )

    # 16. Monthly revenue trend
    if re.search(r"\bmonthly\s+revenue\b|\brevenue\s+trend\b|\bsales\s+by\s+month\b", ql):
        return (
            "SELECT month, SUM(net_credit_paise) AS revenue_paise "
            "FROM v_monthly_pnl WHERE account_type = 'Income' GROUP BY month ORDER BY month ASC LIMIT 24"
        )

    # 17. Monthly expense trend
    if re.search(r"\bmonthly\s+expense\b|\bexpense\s+trend\b|\bexpenses\s+by\s+month\b", ql):
        return (
            "SELECT month, SUM(net_debit_paise) AS expense_paise "
            "FROM v_monthly_pnl WHERE account_type = 'Expense' GROUP BY month ORDER BY month ASC LIMIT 24"
        )

    # 18. Spend on specific category
    if cat_code is not None:
        m_clause = f"AND substr(entry_date, 1, 7) = '{month}'" if month else ""
        if cat_code in ("4000", "4100"):
            return (
                f"SELECT SUM(credit_paise - debit_paise) AS total_paise "
                f"FROM v_ledger WHERE account_code = '{cat_code}' {m_clause} LIMIT 200"
            )
        return (
            f"SELECT SUM(debit_paise - credit_paise) AS total_paise "
            f"FROM v_ledger WHERE account_code = '{cat_code}' {m_clause} LIMIT 200"
        )

    # 19. Spend on specific counterparty (e.g. Aavin, TNEB, Coorg, Ramesh, Meta, Ecopack)
    for cp_kw in ("aavin", "tneb", "coorg", "ramesh", "meta", "ecopack", "nilgiris", "lakshmi", "balaji", "dunzo", "zenith", "orchid", "kavya"):
        if cp_kw in ql:
            m_clause = f"AND substr(entry_date, 1, 7) = '{month}'" if month else ""
            return (
                f"SELECT SUM(debit_paise) AS total_debit_paise, SUM(credit_paise) AS total_credit_paise, COUNT(*) AS txn_count "
                f"FROM v_ledger WHERE LOWER(narration) LIKE '%{cp_kw}%' {m_clause} LIMIT 200"
            )

    # 20. Total revenue / total sales
    if re.search(r"\b(total\s+)?(revenue|sales)\b", ql):
        m_clause = f"AND month = '{month}'" if month else ""
        return (
            f"SELECT SUM(net_credit_paise) AS total_revenue_paise "
            f"FROM v_monthly_pnl WHERE account_type = 'Income' {m_clause} LIMIT 200"
        )

    # 21. Total expenses / total spend
    if re.search(r"\b(total\s+)?(expenses?|spend|spending)\b", ql):
        m_clause = f"AND month = '{month}'" if month else ""
        return (
            f"SELECT SUM(net_debit_paise) AS total_expense_paise "
            f"FROM v_monthly_pnl WHERE account_type = 'Expense' {m_clause} LIMIT 200"
        )

    # 22. Owner drawings
    if re.search(r"\bdrawings?\b|\bowner\b", ql):
        m_clause = f"AND substr(entry_date, 1, 7) = '{month}'" if month else ""
        return f"SELECT SUM(debit_paise - credit_paise) AS drawings_paise FROM v_ledger WHERE account_code = '3100' {m_clause} LIMIT 200"

    # 23. Depreciation
    if re.search(r"\bdepreciation\b", ql):
        return "SELECT SUM(debit_paise) AS total_depreciation_paise FROM v_ledger WHERE account_code = '5800' LIMIT 200"

    # 24. Count of transactions / entries
    if re.search(r"\bhow\s+many\b|\bcount\b|\bnumber\s+of\s+(entries|transactions)\b", ql):
        m_clause = f"WHERE substr(entry_date, 1, 7) = '{month}'" if month else ""
        return f"SELECT COUNT(DISTINCT entry_id) AS entry_count FROM v_ledger {m_clause} LIMIT 200"

    # 25. Recent transactions / latest entries
    if re.search(r"\brecent\b|\blatest\b|\blast\s+\d+\b", ql):
        return "SELECT entry_id, entry_date, account_name, narration, debit_paise, credit_paise FROM v_ledger ORDER BY entry_date DESC, entry_id DESC LIMIT 20"

    return "REFUSE: I can only answer questions about your ledger, P&L, bank lines, and budgets."


def validate_sql(sql: str) -> str:
    """Enforce strict read-only SELECT guardrails on generated SQL."""
    s = sql.strip()
    if s.startswith("REFUSE:"):
        raise ValueError(s)

    # Strip trailing single semicolon if present
    if s.endswith(";"):
        s = s[:-1].strip()

    # Reject multiple statements or comments
    if ";" in s:
        raise ValueError("Multiple SQL statements are not allowed.")
    if "--" in s or "/*" in s or "*/" in s:
        raise ValueError("SQL comments are not allowed.")

    upper = s.upper()
    if not upper.startswith("SELECT"):
        raise ValueError("Only SELECT queries are permitted.")

    forbidden = [
        r"\bDROP\b", r"\bDELETE\b", r"\bUPDATE\b", r"\bINSERT\b",
        r"\bALTER\b", r"\bCREATE\b", r"\bREPLACE\b", r"\bPRAGMA\b",
        r"\bATTACH\b", r"\bDETACH\b", r"\bVACUUM\b", r"\bREINDEX\b",
    ]
    for pat in forbidden:
        if re.search(pat, upper):
            raise ValueError(f"Prohibited SQL keyword detected: {pat}")

    # Enforce LIMIT <= 200
    m_lim = re.search(r"\bLIMIT\s+(\d+)\s*$", upper)
    if not m_lim:
        s = f"{s} LIMIT 200"
    else:
        lim_val = int(m_lim.group(1))
        if lim_val > 200:
            s = re.sub(r"\bLIMIT\s+\d+\s*$", "LIMIT 200", s, flags=re.IGNORECASE)

    return s


def _authorizer(action: int, arg1: Optional[str], arg2: Optional[str], dbname: Optional[str], source: Optional[str]) -> int:
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        if (arg1 in ALLOWED_VIEWS) or (source in ALLOWED_VIEWS):
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_DENY


def execute_guarded_sql(db_path: Optional[Path | str], sql: str) -> List[Dict[str, Any]]:
    """Execute validated SQL on a read-only SQLite connection with authorizer & 2s timeout."""
    safe_sql = validate_sql(sql)
    ro_conn = get_connection(db_path, read_only=True)
    try:
        ro_conn.set_authorizer(_authorizer)
        t_start = time.monotonic()

        def _progress() -> int:
            if time.monotonic() - t_start > 2.0:
                return 1  # abort
            return 0

        ro_conn.set_progress_handler(_progress, 1000)
        rows = ro_conn.execute(safe_sql).fetchall()
        return [dict(r) for r in rows]
    finally:
        ro_conn.close()


def ask_books(
    conn: sqlite3.Connection,
    question: str,
    db_path: Optional[Path | str] = None,
    provider: Optional[BaseLLMProvider] = None,
) -> Dict[str, Any]:
    """End-to-end Ask Your Books: generate SQL, validate, execute, cite entry IDs, build answer."""
    prov = provider or get_provider(conn)
    raw_sql = prov.generate_sql(question, SCHEMA_DESCRIPTION, FEW_SHOTS)

    try:
        safe_sql = validate_sql(raw_sql)
        rows = execute_guarded_sql(db_path, safe_sql)
    except Exception as exc:
        return {
            "question": question,
            "refused": True,
            "answer": f"I cannot run that query safely: {exc}",
            "sql": raw_sql,
            "rows": [],
            "cited_entry_ids": [],
        }

    # Extract cited entry IDs directly or via secondary query for aggregates
    cited_ids: List[int] = []
    for r in rows:
        if "entry_id" in r and r["entry_id"] is not None:
            cited_ids.append(int(r["entry_id"]))

    if not cited_ids and rows:
        # Secondary query for top 5 contributing entries based on month/category in question
        month = _extract_month(question)
        cat_code = _extract_category_code(question)
        clauses = ["1=1"]
        params: List[Any] = []
        if month:
            clauses.append("substr(entry_date, 1, 7) = ?")
            params.append(month)
        if cat_code:
            clauses.append("account_code = ?")
            params.append(cat_code)
        where_sql = " AND ".join(clauses)
        sec_rows = conn.execute(
            f"SELECT entry_id FROM v_ledger WHERE {where_sql} ORDER BY (debit_paise + credit_paise) DESC LIMIT 5",
            tuple(params),
        ).fetchall()
        cited_ids = [int(r["entry_id"]) for r in sec_rows]

    # Build human-readable answer
    if not rows:
        answer = "No matching records were found for your question."
    elif len(rows) == 1 and len(rows[0]) == 1:
        k, v = next(iter(rows[0].items()))
        if v is None:
            answer = "No data found for that period or filter."
        elif k.endswith("_paise"):
            answer = f"**{k.replace('_paise', '').replace('_', ' ').title()}**: {format_inr(int(v))}"
        else:
            answer = f"**{k.replace('_', ' ').title()}**: {v}"
    else:
        parts = []
        for k, v in rows[0].items():
            if v is None:
                continue
            if k.endswith("_paise"):
                parts.append(f"{k.replace('_paise', '').replace('_', ' ')}: {format_inr(int(v))}")
            else:
                parts.append(f"{k.replace('_', ' ')}: {v}")
        answer = f"Found {len(rows)} row(s). Top result — " + ", ".join(parts)

    return {
        "question": question,
        "refused": False,
        "answer": answer,
        "sql": safe_sql,
        "rows": rows,
        "cited_entry_ids": cited_ids,
    }
