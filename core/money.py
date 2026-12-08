"""Integer paise money utilities and Indian Rupee (INR) formatting.

All monetary values in ReceiptBooks AI are stored strictly as integer paise
(1 INR = 100 paise). Floating-point arithmetic is never used for money storage.
"""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Union

MoneyInput = Union[int, float, str, Decimal]


def to_paise(amount: MoneyInput) -> int:
    """Convert a rupee amount (int, float, str, or Decimal) to integer paise."""
    if isinstance(amount, bool):
        raise TypeError("Boolean cannot be converted to paise")
    if isinstance(amount, Decimal):
        dec = amount
    elif isinstance(amount, int):
        dec = Decimal(amount)
    elif isinstance(amount, float):
        dec = Decimal(str(amount))
    elif isinstance(amount, str):
        cleaned = amount.replace("₹", "").replace(",", "").strip()
        if not cleaned:
            raise ValueError("Empty money string")
        dec = Decimal(cleaned)
    else:
        raise TypeError(f"Unsupported type for money conversion: {type(amount)}")

    paise = (dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return int(paise)


def format_inr(paise: int, include_symbol: bool = True) -> str:
    """Format integer paise in ₹ with Indian digit grouping (e.g. ₹1,25,000.50)."""
    if not isinstance(paise, int) or isinstance(paise, bool):
        raise TypeError(f"paise must be an int, got {type(paise)}")

    negative = paise < 0
    abs_paise = abs(paise)
    rupees_part = abs_paise // 100
    paise_part = abs_paise % 100

    s = str(rupees_part)
    if len(s) <= 3:
        grouped = s
    else:
        last_three = s[-3:]
        rest = s[:-3]
        groups = []
        while len(rest) > 2:
            groups.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.append(rest)
        groups.reverse()
        grouped = ",".join(groups) + "," + last_three

    sign = "-" if negative else ""
    symbol = "₹" if include_symbol else ""
    return f"{sign}{symbol}{grouped}.{paise_part:02d}"


def parse_inr(text: str) -> int:
    """Parse an INR formatted string (e.g. '₹1,25,000.50') into integer paise."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    cleaned = re.sub(r"[₹,\s]", "", text.strip())
    if not cleaned:
        raise ValueError(f"Cannot parse empty money string: {text!r}")
    return to_paise(cleaned)
