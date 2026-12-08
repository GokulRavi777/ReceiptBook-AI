"""Monthly budget vs actual variance analysis and CFO commentary with numeric guard."""

from __future__ import annotations

import calendar
import re
import sqlite3
from typing import Any, Dict, List, Optional, Set

from core.money import format_inr
from core.providers.base import BaseLLMProvider
from core.statements import income_statement


def _month_bounds(month: str) -> tuple[str, str]:
    yr, mo = map(int, month.split("-"))
    last = calendar.monthrange(yr, mo)[1]
    return f"{yr:04d}-{mo:02d}-01", f"{yr:04d}-{mo:02d}-{last:02d}"


def _prior_month(month: str) -> str:
    yr, mo = map(int, month.split("-"))
    if mo == 1:
        return f"{yr - 1:04d}-12"
    return f"{yr:04d}-{mo - 1:02d}"


def extract_numbers(text: str) -> List[float]:
    """Extract numeric values from text (ignoring commas)."""
    cleaned = text.replace(",", "")
    matches = re.findall(r"-?\d+(?:\.\d+)?", cleaned)
    return [float(m) for m in matches]


def verify_numeric_consistency(text: str, allowed_numbers: Set[float], tol: float = 0.2) -> bool:
    """Return True iff every number in text appears in allowed_numbers within tolerance."""
    nums = extract_numbers(text)
    if not nums:
        return True
    for n in nums:
        if any(abs(n - a) <= tol or abs(abs(n) - abs(a)) <= tol for a in allowed_numbers):
            continue
        return False
    return True


def _build_allowed_numbers(summary: Dict[str, Any]) -> Set[float]:
    allowed: Set[float] = {0.0, 1.0, 2.0, 3.0, 10.0}  # structural counts/threshold
    for k in ("revenue_paise", "prior_revenue_paise", "net_profit_paise", "prior_net_profit_paise", "cash_position_paise"):
        val = summary.get(k)
        if val is not None:
            allowed.add(float(val))
            allowed.add(round(float(val) / 100.0, 2))
            allowed.add(round(float(val) / 100.0, 0))
    for k in ("revenue_change_pct",):
        if summary.get(k) is not None:
            allowed.add(round(float(summary[k]), 1))
            allowed.add(round(float(summary[k]), 2))
    for v in summary.get("variances", []):
        for fk in ("budget_paise", "actual_paise", "variance_paise"):
            val = v[fk]
            allowed.add(float(val))
            allowed.add(round(float(val) / 100.0, 2))
            allowed.add(round(float(val) / 100.0, 0))
        allowed.add(round(float(v["variance_pct"]), 1))
        allowed.add(round(float(v["variance_pct"]), 2))
    return allowed


def _template_commentary(summary: Dict[str, Any]) -> str:
    month = summary["month"]
    rev = format_inr(summary["revenue_paise"])
    prior_rev = format_inr(summary["prior_revenue_paise"])
    chg = summary["revenue_change_pct"]
    profit = format_inr(summary["net_profit_paise"])
    cash = format_inr(summary["cash_position_paise"])
    top_v = summary["top_3_variances"]

    lines = [
        f"CFO Summary for {month}: Revenue was {rev} vs prior month {prior_rev} ({chg:+.1f}%). "
        f"Net profit stood at {profit} with closing cash & bank balance of {cash}."
    ]
    if top_v:
        drivers_txt = "; ".join(
            f"{v['account_name']} ({v['variance_pct']:+.1f}%, {format_inr(v['variance_paise'])})"
            for v in top_v
        )
        lines.append(f"Top budget variances: {drivers_txt}.")
    return " ".join(lines)


def analyze_variance(
    conn: sqlite3.Connection,
    month: str,
    provider: Optional[BaseLLMProvider] = None,
) -> Dict[str, Any]:
    """Compute monthly budget vs actual, top 3 variance drivers, and guarded CFO commentary."""
    d_from, d_to = _month_bounds(month)
    p_month = _prior_month(month)
    p_from, p_to = _month_bounds(p_month)

    pnl = income_statement(conn, d_from, d_to, p_from, p_to)

    rows = conn.execute(
        """
        SELECT month, account_code, account_name, budget_paise, actual_paise, variance_paise
        FROM v_budget_vs_actual
        WHERE month = ?
        ORDER BY account_code ASC
        """,
        (month,),
    ).fetchall()

    variances: List[Dict[str, Any]] = []
    for r in rows:
        b = int(r["budget_paise"])
        a = int(r["actual_paise"])
        v = int(r["variance_paise"])
        pct = round((v / b * 100.0), 2) if b > 0 else 0.0
        flagged = abs(pct) > 10.0

        # Top contributing ledger entries for this account in this month
        drivers = conn.execute(
            """
            SELECT entry_id, entry_date, narration, debit_paise AS amount_paise
            FROM ledger
            WHERE status = 'POSTED'
              AND account_code = ?
              AND substr(entry_date, 1, 7) = ?
              AND debit_paise > 0
            ORDER BY debit_paise DESC
            LIMIT 3
            """,
            (r["account_code"], month),
        ).fetchall()

        variances.append(
            {
                "account_code": r["account_code"],
                "account_name": r["account_name"],
                "budget_paise": b,
                "actual_paise": a,
                "variance_paise": v,
                "variance_pct": pct,
                "flagged": flagged,
                "drivers": [dict(d) for d in drivers],
            }
        )

    top_3 = sorted(variances, key=lambda x: abs(x["variance_paise"]), reverse=True)[:3]

    # Cash position as of month end
    cash_row = conn.execute(
        """
        SELECT COALESCE(SUM(debit_paise - credit_paise), 0) AS bal
        FROM ledger
        WHERE account_code IN ('1000', '1010')
          AND status IN ('POSTED', 'REVERSED')
          AND entry_date <= ?
        """,
        (d_to,),
    ).fetchone()
    cash_pos = int(cash_row["bal"])

    rev = pnl["total_revenue_paise"]
    prior_rev = pnl["prior_revenue_paise"] or 0
    rev_chg = round(((rev - prior_rev) / prior_rev * 100.0), 1) if prior_rev > 0 else 0.0

    # 3 rule-based recommended actions
    actions: List[str] = []
    overruns = [v for v in variances if v["variance_pct"] > 10.0]
    if overruns:
        worst = max(overruns, key=lambda x: x["variance_paise"])
        actions.append(
            f"Audit {worst['account_name']} overrun ({worst['variance_pct']:+.1f}% vs budget) and negotiate vendor rates."
        )
    else:
        actions.append("All expense categories are within +10% budget tolerance; maintain current spend discipline.")

    if rev_chg < 0:
        actions.append(f"Revenue declined {rev_chg:.1f}% MoM; launch targeted weekend combo promotions or catering outreach.")
    else:
        actions.append(f"Revenue grew {rev_chg:+.1f}% MoM; lock in high-margin catering contracts to sustain momentum.")

    min_cash = int(
        (conn.execute("SELECT value FROM settings WHERE key = 'MIN_CASH_PAISE'").fetchone() or {"value": "5000000"})["value"]
    )
    if cash_pos < min_cash:
        actions.append(f"Cash ({format_inr(cash_pos)}) is below safety buffer ({format_inr(min_cash)}); accelerate AR collections.")
    else:
        actions.append(f"Cash buffer is healthy at {format_inr(cash_pos)}; consider allocating surplus to supplier early-pay discounts.")

    summary = {
        "month": month,
        "revenue_paise": rev,
        "prior_revenue_paise": prior_rev,
        "revenue_change_pct": rev_chg,
        "net_profit_paise": pnl["net_profit_paise"],
        "prior_net_profit_paise": pnl["prior_net_profit_paise"] or 0,
        "cash_position_paise": cash_pos,
        "variances": variances,
        "top_3_variances": top_3,
        "recommended_actions": actions,
    }

    # Commentary with numeric consistency guard
    commentary = None
    used_fallback = True
    if provider is not None and not provider.is_simulated:
        candidate = provider.generate_commentary(summary)
        if candidate and verify_numeric_consistency(candidate, _build_allowed_numbers(summary)):
            commentary = candidate
            used_fallback = False

    if commentary is None:
        commentary = _template_commentary(summary)

    summary["commentary"] = commentary
    summary["commentary_source"] = "template" if used_fallback else provider.name  # type: ignore[union-attr]
    return summary
