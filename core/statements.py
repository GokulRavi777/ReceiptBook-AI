"""Financial statements (P&L, Balance Sheet, Cash Flow), ratios, and Excel export."""

from __future__ import annotations

import io
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.styles import Font

from core.ledger import trial_balance
from core.money import format_inr

FIXED_EXPENSE_CODES = {"5100", "5200", "5500", "5600", "5800"}
VARIABLE_EXPENSE_CODES = {"5000", "5300", "5400", "5700", "5850", "5900"}


def _period_sums(conn: sqlite3.Connection, date_from: str, date_to: str) -> Dict[str, Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT
            a.code,
            a.name,
            a.type,
            a.normal_side,
            COALESCE(SUM(l.debit_paise), 0) AS debits,
            COALESCE(SUM(l.credit_paise), 0) AS credits
        FROM accounts a
        LEFT JOIN ledger l ON a.code = l.account_code
            AND l.status IN ('POSTED', 'REVERSED')
            AND l.entry_date BETWEEN ? AND ?
        GROUP BY a.code, a.name, a.type, a.normal_side
        ORDER BY a.code ASC
        """,
        (date_from, date_to),
    ).fetchall()
    out: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        d = int(r["debits"])
        c = int(r["credits"])
        net = (d - c) if r["normal_side"] == "DEBIT" else (c - d)
        out[r["code"]] = {
            "code": r["code"],
            "name": r["name"],
            "type": r["type"],
            "normal_side": r["normal_side"],
            "net_paise": net,
        }
    return out


def income_statement(
    conn: sqlite3.Connection,
    date_from: str,
    date_to: str,
    prior_from: Optional[str] = None,
    prior_to: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute Income Statement (P&L) for a date range with optional prior-period comparison."""
    cur = _period_sums(conn, date_from, date_to)
    prior = _period_sums(conn, prior_from, prior_to) if (prior_from and prior_to) else {}

    revenues = [v for v in cur.values() if v["type"] == "Income"]
    expenses = [v for v in cur.values() if v["type"] == "Expense"]

    for item in revenues + expenses:
        p_item = prior.get(item["code"])
        item["prior_paise"] = p_item["net_paise"] if p_item else None

    total_rev = sum(r["net_paise"] for r in revenues)
    cogs = cur.get("5000", {}).get("net_paise", 0)
    gross_profit = total_rev - cogs
    total_exp = sum(e["net_paise"] for e in expenses)
    net_profit = total_rev - total_exp

    prior_rev = sum(v["net_paise"] for v in prior.values() if v["type"] == "Income") if prior else None
    prior_exp = sum(v["net_paise"] for v in prior.values() if v["type"] == "Expense") if prior else None
    prior_net = (prior_rev - prior_exp) if (prior_rev is not None and prior_exp is not None) else None

    return {
        "date_from": date_from,
        "date_to": date_to,
        "revenues": revenues,
        "expenses": expenses,
        "total_revenue_paise": total_rev,
        "cogs_paise": cogs,
        "gross_profit_paise": gross_profit,
        "total_expenses_paise": total_exp,
        "net_profit_paise": net_profit,
        "prior_revenue_paise": prior_rev,
        "prior_expenses_paise": prior_exp,
        "prior_net_profit_paise": prior_net,
    }


def balance_sheet(conn: sqlite3.Connection, as_of: str) -> Dict[str, Any]:
    """Compute Balance Sheet as of a date with Assets = Liabilities + Equity check."""
    tb = trial_balance(conn, as_of=as_of)

    assets: List[Dict[str, Any]] = []
    liabilities: List[Dict[str, Any]] = []
    equity: List[Dict[str, Any]] = []

    total_assets = 0
    total_liabilities = 0
    total_equity_base = 0
    total_income = 0
    total_expense = 0

    for row in tb:
        t = row["type"]
        net = row["net_balance_paise"]
        if t == "Asset":
            assets.append({"code": row["code"], "name": row["name"], "balance_paise": net})
            total_assets += net
        elif t == "Contra-asset":
            assets.append({"code": row["code"], "name": f"{row['name']} (Contra)", "balance_paise": -net})
            total_assets -= net
        elif t == "Liability":
            liabilities.append({"code": row["code"], "name": row["name"], "balance_paise": net})
            total_liabilities += net
        elif t == "Equity":
            # 3000 Owner's Capital (CREDIT normal), 3100 Owner's Drawings (DEBIT normal)
            signed = net if row["normal_side"] == "CREDIT" else -net
            equity.append({"code": row["code"], "name": row["name"], "balance_paise": signed})
            total_equity_base += signed
        elif t == "Income":
            total_income += net
        elif t == "Expense":
            total_expense += net

    retained_profit = total_income - total_expense
    equity.append({"code": "RE", "name": "Current Period Net Profit", "balance_paise": retained_profit})
    total_equity = total_equity_base + retained_profit

    diff = total_assets - (total_liabilities + total_equity)
    return {
        "as_of": as_of,
        "assets": assets,
        "liabilities": liabilities,
        "equity": equity,
        "total_assets_paise": total_assets,
        "total_liabilities_paise": total_liabilities,
        "total_equity_paise": total_equity,
        "current_profit_paise": retained_profit,
        "balanced": diff == 0,
        "difference_paise": diff,
    }


def cash_flow_statement(conn: sqlite3.Connection, date_from: str, date_to: str) -> Dict[str, Any]:
    """Direct-method Cash Flow Statement classified by cash_flow_class of counter-accounts."""
    # Find all posted/reversed entries in date range that touch Cash (1000) or Bank (1010)
    entries = conn.execute(
        """
        SELECT DISTINCT entry_id AS id, entry_date, narration
        FROM ledger
        WHERE status IN ('POSTED', 'REVERSED')
          AND entry_date BETWEEN ? AND ?
          AND account_code IN ('1000', '1010')
        ORDER BY entry_date ASC, entry_id ASC
        """,
        (date_from, date_to),
    ).fetchall()

    operating = 0
    investing = 0
    financing = 0
    details: Dict[str, List[Dict[str, Any]]] = {"operating": [], "investing": [], "financing": []}

    for je in entries:
        lines = conn.execute(
            """
            SELECT l.account_code, l.debit_paise, l.credit_paise, a.name, a.cash_flow_class
            FROM ledger l
            JOIN accounts a ON l.account_code = a.code
            WHERE l.entry_id = ?
            """,
            (je["id"],),
        ).fetchall()

        cash_net = sum(int(l["debit_paise"]) - int(l["credit_paise"]) for l in lines if l["account_code"] in ("1000", "1010"))
        if cash_net == 0:
            continue  # internal transfer between Cash 1000 and Bank 1010

        non_cash_lines = [l for l in lines if l["account_code"] not in ("1000", "1010")]
        if not non_cash_lines:
            continue

        # Classify by primary counter-account's cash_flow_class
        # Exclude GST lines when choosing primary class if another counter-account exists
        primary = next((l for l in non_cash_lines if l["account_code"] not in ("1100", "2100")), non_cash_lines[0])
        cf_class = primary["cash_flow_class"]
        if cf_class not in ("operating", "investing", "financing"):
            cf_class = "operating"

        if cf_class == "operating":
            operating += cash_net
        elif cf_class == "investing":
            investing += cash_net
        elif cf_class == "financing":
            financing += cash_net

        details[cf_class].append(
            {
                "entry_id": je["id"],
                "date": je["entry_date"],
                "narration": je["narration"],
                "counter_account": f"{primary['account_code']} {primary['name']}",
                "cash_flow_paise": cash_net,
            }
        )

    # Beginning cash (before date_from)
    beg_row = conn.execute(
        """
        SELECT COALESCE(SUM(debit_paise - credit_paise), 0) AS bal
        FROM ledger
        WHERE account_code IN ('1000', '1010')
          AND status IN ('POSTED', 'REVERSED')
          AND entry_date < ?
        """,
        (date_from,),
    ).fetchone()
    beginning_cash = int(beg_row["bal"])
    net_change = operating + investing + financing
    ending_cash = beginning_cash + net_change

    return {
        "date_from": date_from,
        "date_to": date_to,
        "operating_paise": operating,
        "investing_paise": investing,
        "financing_paise": financing,
        "net_change_paise": net_change,
        "beginning_cash_paise": beginning_cash,
        "ending_cash_paise": ending_cash,
        "details": details,
    }


def financial_ratios(
    conn: sqlite3.Connection,
    date_from: str,
    date_to: str,
    as_of: Optional[str] = None,
) -> Dict[str, Any]:
    """Compute profitability, liquidity, efficiency, and break-even ratios."""
    pnl = income_statement(conn, date_from, date_to)
    bs = balance_sheet(conn, as_of or date_to)

    rev = pnl["total_revenue_paise"]
    gross_profit = pnl["gross_profit_paise"]
    net_profit = pnl["net_profit_paise"]

    gross_margin = (gross_profit / rev * 100.0) if rev > 0 else 0.0
    net_margin = (net_profit / rev * 100.0) if rev > 0 else 0.0

    expense_to_rev = {}
    fixed_total = 0
    variable_total = 0
    cost_classification_table: List[Dict[str, Any]] = []

    for exp in pnl["expenses"]:
        amt = exp["net_paise"]
        pct = (amt / rev * 100.0) if rev > 0 else 0.0
        expense_to_rev[exp["name"]] = round(pct, 2)
        cls = "Fixed" if exp["code"] in FIXED_EXPENSE_CODES else "Variable"
        if cls == "Fixed":
            fixed_total += amt
        else:
            variable_total += amt
        cost_classification_table.append(
            {
                "code": exp["code"],
                "name": exp["name"],
                "classification": cls,
                "amount_paise": amt,
                "pct_of_revenue": round(pct, 2),
            }
        )

    cm_ratio = ((rev - variable_total) / rev) if rev > 0 else 0.0
    break_even_sales_paise = int(round(fixed_total / cm_ratio)) if cm_ratio > 0 else 0

    # Liquidity ratios from Balance Sheet
    asset_map = {a["code"]: a["balance_paise"] for a in bs["assets"]}
    liab_map = {l["code"]: l["balance_paise"] for l in bs["liabilities"]}

    cash_bank = asset_map.get("1000", 0) + asset_map.get("1010", 0)
    ar = asset_map.get("1200", 0)
    gst_in = asset_map.get("1100", 0)
    inventory = asset_map.get("1300", 0)
    current_assets = cash_bank + ar + gst_in + inventory
    quick_assets = cash_bank + ar
    current_liabilities = sum(liab_map.values())

    current_ratio = (current_assets / current_liabilities) if current_liabilities > 0 else None
    quick_ratio = (quick_assets / current_liabilities) if current_liabilities > 0 else None

    days = max(1, (datetime.strptime(date_to, "%Y-%m-%d").date() - datetime.strptime(date_from, "%Y-%m-%d").date()).days + 1)
    receivables_days = (ar / rev * days) if rev > 0 else 0.0
    ap = liab_map.get("2000", 0)
    cogs = pnl["cogs_paise"]
    payables_days = (ap / cogs * days) if cogs > 0 else 0.0

    return {
        "gross_margin_pct": round(gross_margin, 2),
        "net_margin_pct": round(net_margin, 2),
        "expense_to_revenue_pct": expense_to_rev,
        "current_ratio": round(current_ratio, 2) if current_ratio is not None else None,
        "quick_ratio": round(quick_ratio, 2) if quick_ratio is not None else None,
        "receivables_days": round(receivables_days, 1),
        "payables_days": round(payables_days, 1),
        "fixed_costs_paise": fixed_total,
        "variable_costs_paise": variable_total,
        "contribution_margin_ratio": round(cm_ratio, 4),
        "break_even_sales_paise": break_even_sales_paise,
        "cost_classification_table": cost_classification_table,
    }


def export_statements_excel(
    conn: sqlite3.Connection,
    date_from: str,
    date_to: str,
    as_of: Optional[str] = None,
    output_path: Optional[Path] = None,
) -> bytes:
    """Export Income Statement, Balance Sheet, Cash Flow, Ratios, and Trial Balance to Excel."""
    as_of_date = as_of or date_to
    pnl = income_statement(conn, date_from, date_to)
    bs = balance_sheet(conn, as_of_date)
    cf = cash_flow_statement(conn, date_from, date_to)
    ratios = financial_ratios(conn, date_from, date_to, as_of_date)
    tb = trial_balance(conn, as_of_date)

    wb = openpyxl.Workbook()
    bold = Font(bold=True)
    biz_row = conn.execute("SELECT value FROM settings WHERE key = 'BUSINESS_NAME'").fetchone()
    biz_name = biz_row["value"] if biz_row else "ReceiptBooks AI"

    # 1. Income Statement
    ws_pnl = wb.active
    ws_pnl.title = "Income Statement"
    ws_pnl.append([f"{biz_name} - Income Statement", f"{date_from} to {date_to}"])
    ws_pnl["A1"].font = bold
    ws_pnl.append(["Code", "Account", "Type", "Amount (INR)"])
    for r in pnl["revenues"] + pnl["expenses"]:
        ws_pnl.append([r["code"], r["name"], r["type"], format_inr(r["net_paise"])])
    ws_pnl.append(["", "Total Revenue", "", format_inr(pnl["total_revenue_paise"])])
    ws_pnl.append(["", "Gross Profit", "", format_inr(pnl["gross_profit_paise"])])
    ws_pnl.append(["", "Total Expenses", "", format_inr(pnl["total_expenses_paise"])])
    ws_pnl.append(["", "Net Profit", "", format_inr(pnl["net_profit_paise"])])

    # 2. Balance Sheet
    ws_bs = wb.create_sheet("Balance Sheet")
    ws_bs.append([f"{biz_name} - Balance Sheet", f"As of {as_of_date}"])
    ws_bs["A1"].font = bold
    ws_bs.append(["Section", "Code", "Account", "Balance (INR)"])
    for a in bs["assets"]:
        ws_bs.append(["Asset", a["code"], a["name"], format_inr(a["balance_paise"])])
    ws_bs.append(["Asset", "", "Total Assets", format_inr(bs["total_assets_paise"])])
    for l in bs["liabilities"]:
        ws_bs.append(["Liability", l["code"], l["name"], format_inr(l["balance_paise"])])
    ws_bs.append(["Liability", "", "Total Liabilities", format_inr(bs["total_liabilities_paise"])])
    for e in bs["equity"]:
        ws_bs.append(["Equity", e["code"], e["name"], format_inr(e["balance_paise"])])
    ws_bs.append(["Equity", "", "Total Equity", format_inr(bs["total_equity_paise"])])
    ws_bs.append(["Check", "", "Balanced?", "YES" if bs["balanced"] else f"NO ({bs['difference_paise']})"])

    # 3. Cash Flow
    ws_cf = wb.create_sheet("Cash Flow")
    ws_cf.append([f"{biz_name} - Cash Flow (Direct Method)", f"{date_from} to {date_to}"])
    ws_cf.append(["Category", "Amount (INR)"])
    ws_cf.append(["Operating Activities", format_inr(cf["operating_paise"])])
    ws_cf.append(["Investing Activities", format_inr(cf["investing_paise"])])
    ws_cf.append(["Financing Activities", format_inr(cf["financing_paise"])])
    ws_cf.append(["Net Change in Cash", format_inr(cf["net_change_paise"])])
    ws_cf.append(["Beginning Cash", format_inr(cf["beginning_cash_paise"])])
    ws_cf.append(["Ending Cash", format_inr(cf["ending_cash_paise"])])

    # 4. Ratios
    ws_rat = wb.create_sheet("Ratios")
    ws_rat.append(["Metric", "Value"])
    ws_rat.append(["Gross Margin %", f"{ratios['gross_margin_pct']}%"])
    ws_rat.append(["Net Margin %", f"{ratios['net_margin_pct']}%"])
    ws_rat.append(["Break-Even Sales", format_inr(ratios["break_even_sales_paise"])])
    ws_rat.append(["Receivables Days", ratios["receivables_days"]])
    ws_rat.append(["Payables Days", ratios["payables_days"]])

    # 5. Trial Balance
    ws_tb = wb.create_sheet("Trial Balance")
    ws_tb.append(["Code", "Account", "Type", "Debit (INR)", "Credit (INR)", "Net (INR)"])
    for row in tb:
        ws_tb.append([
            row["code"],
            row["name"],
            row["type"],
            format_inr(row["total_debit_paise"]),
            format_inr(row["total_credit_paise"]),
            format_inr(row["net_balance_paise"]),
        ])

    buf = io.BytesIO()
    wb.save(buf)
    raw_bytes = buf.getvalue()
    if output_path is not None:
        Path(output_path).write_bytes(raw_bytes)
    return raw_bytes
