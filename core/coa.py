"""Chart of Accounts (COA) definition and helpers for Brew & Bites Café."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class AccountDef:
    code: str
    name: str
    type: str  # Asset, Contra-asset, Liability, Equity, Income, Expense
    normal_side: str  # DEBIT or CREDIT
    cash_flow_class: str  # cash, operating, investing, financing, non-cash
    gst_rate: float = 0.0  # illustrative default GST rate (0.0, 0.05, 0.18)


CHART_OF_ACCOUNTS: List[AccountDef] = [
    AccountDef("1000", "Cash", "Asset", "DEBIT", "cash", 0.0),
    AccountDef("1010", "Bank", "Asset", "DEBIT", "cash", 0.0),
    AccountDef("1100", "GST Input Credit", "Asset", "DEBIT", "operating", 0.0),
    AccountDef("1200", "Accounts Receivable", "Asset", "DEBIT", "operating", 0.0),
    AccountDef("1300", "Inventory", "Asset", "DEBIT", "operating", 0.0),
    AccountDef("1500", "Equipment", "Asset", "DEBIT", "investing", 0.0),
    AccountDef("1590", "Accumulated Depreciation", "Contra-asset", "CREDIT", "non-cash", 0.0),
    AccountDef("2000", "Accounts Payable", "Liability", "CREDIT", "operating", 0.0),
    AccountDef("2100", "GST Output Payable", "Liability", "CREDIT", "operating", 0.0),
    AccountDef("2200", "Salaries Payable", "Liability", "CREDIT", "operating", 0.0),
    AccountDef("3000", "Owner's Capital", "Equity", "CREDIT", "financing", 0.0),
    AccountDef("3100", "Owner's Drawings", "Equity", "DEBIT", "financing", 0.0),
    AccountDef("4000", "Food and Beverage Sales", "Income", "CREDIT", "operating", 0.05),
    AccountDef("4100", "Catering Sales", "Income", "CREDIT", "operating", 0.05),
    AccountDef("5000", "Raw Materials (COGS)", "Expense", "DEBIT", "operating", 0.05),
    AccountDef("5100", "Rent", "Expense", "DEBIT", "operating", 0.0),
    AccountDef("5200", "Utilities", "Expense", "DEBIT", "operating", 0.18),
    AccountDef("5300", "Travel and Transport", "Expense", "DEBIT", "operating", 0.0),
    AccountDef("5400", "Kitchen and Office Supplies", "Expense", "DEBIT", "operating", 0.18),
    AccountDef("5500", "Salaries and Wages", "Expense", "DEBIT", "operating", 0.0),
    AccountDef("5600", "Marketing", "Expense", "DEBIT", "operating", 0.18),
    AccountDef("5700", "Repairs and Maintenance", "Expense", "DEBIT", "operating", 0.18),
    AccountDef("5800", "Depreciation", "Expense", "DEBIT", "non-cash", 0.0),
    AccountDef("5850", "Bank Charges", "Expense", "DEBIT", "operating", 0.0),
    AccountDef("5900", "Miscellaneous", "Expense", "DEBIT", "operating", 0.0),
]

COA_BY_CODE: Dict[str, AccountDef] = {acct.code: acct for acct in CHART_OF_ACCOUNTS}


def get_account(code: str) -> Optional[AccountDef]:
    """Return AccountDef for code or None."""
    return COA_BY_CODE.get(code)


def get_coa_summary() -> List[Dict[str, str]]:
    """Return a list of dicts suitable for LLM prompts and UI dropdowns."""
    return [
        {
            "code": a.code,
            "name": a.name,
            "type": a.type,
            "normal_side": a.normal_side,
            "cash_flow_class": a.cash_flow_class,
        }
        for a in CHART_OF_ACCOUNTS
    ]
