"""Deterministic mock data generator for Brew & Bites Café (SEED=42)."""

from __future__ import annotations

import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.money import to_paise
from mock_data.receipts import generate_receipts

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent.parent / "data" / "mock"


def _add_noise_text(rng: random.Random, text: str) -> str:
    """Apply realistic casing noise or minor truncation."""
    r = rng.random()
    if r < 0.15:
        return text.lower()
    if r < 0.25:
        return text.title()
    return text


def _upi_ref(rng: random.Random) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(12))


def generate_all(output_dir: Optional[Path] = None, seed: int = 42) -> Dict[str, Any]:
    """Generate all deterministic mock datasets and return summary metadata."""
    out = output_dir or DEFAULT_OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    start_date = date(2025, 12, 1)
    end_date = date(2026, 11, 30)
    num_days = (end_date - start_date).days + 1  # 365 days

    bank_rows: List[Dict[str, Any]] = []
    messages: List[Dict[str, Any]] = []
    ground_truth: List[Dict[str, Any]] = []
    seeded_faults: Dict[str, List[Dict[str, Any]]] = {
        "duplicate_bank_lines": [],
        "duplicate_messages": [],
        "reconciliation_mismatches": [],
        "outlier_expenses": [],
        "ambiguous_narrations": [],
        "messy_typo_messages": [],
    }

    txn_counter = 0

    def next_ref(prefix: str) -> str:
        nonlocal txn_counter
        txn_counter += 1
        return f"{prefix}-{txn_counter:04d}"

    # 1. Daily sales settlements (365 days)
    for d_idx in range(num_days):
        cur = start_date + timedelta(days=d_idx)
        base = 22000.0
        if cur.weekday() >= 5:
            base *= 1.35
        if cur.month in (12, 1, 10, 11):
            base *= 1.15
        elif cur.month in (4, 5, 6):
            base *= 0.90
        amt_rupees = round(base * rng.uniform(0.88, 1.12), 2)
        amt_paise = to_paise(amt_rupees)
        ref = next_ref("BANK")
        if rng.random() < 0.55:
            narr = f"UPI/CR/{_upi_ref(rng)}/PAYTM SETTLEMENT/AXIS/CAFE SALES"
        else:
            narr = f"POS SETTLEMENT {cur.strftime('%d%b').upper()} BATCH {rng.randint(100, 999)}"
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": cur.isoformat(),
                "narration": _add_noise_text(rng, narr),
                "debit_paise": 0,
                "credit_paise": amt_paise,
                "anomaly_type": None,
                "can_message": False,
                "expected_debit": "1010",
                "expected_credit": "4000",
                "counterparty": "PAYTM SETTLEMENT",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": cur.isoformat(),
                "narration": narr,
                "expected_debit_account": "1010",
                "expected_credit_account": "4000",
                "expected_amount_paise": amt_paise,
                "anomaly_type": None,
            }
        )

    # Monthly & periodic items across 12 months
    months = [(2025, 12)] + [(2026, m) for m in range(1, 12)]
    staff = [
        ("KARTHIK S", 35000),
        ("PRIYA M", 30000),
        ("ARJUN K", 25000),
        ("DIVYA R", 20000),
    ]
    catering_clients = ["ZENITH TECH PVT LTD", "ORCHID SCHOOL", "KAVYA EVENTS"]

    for yr, mo in months:
        # Rent (1st to 3rd)
        rent_day = date(yr, mo, rng.randint(1, 3))
        ref = next_ref("BANK")
        narr = f"NEFT/DR/LANDLORD LAKSHMI PROPERTIES/RENT {yr}-{mo:02d}"
        amt_paise = to_paise(45000)
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": rent_day.isoformat(),
                "narration": narr,
                "debit_paise": amt_paise,
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": True,
                "expected_debit": "5100",
                "expected_credit": "1010",
                "counterparty": "LAKSHMI PROPERTIES",
                "msg_template": f"paid rent 45000 to lakshmi properties",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": rent_day.isoformat(),
                "narration": narr,
                "expected_debit_account": "5100",
                "expected_credit_account": "1010",
                "expected_amount_paise": amt_paise,
                "anomaly_type": None,
            }
        )

        # Salaries on last working day (28th-30th)
        sal_day = date(yr, mo, 28)
        for s_name, s_amt in staff:
            ref = next_ref("BANK")
            narr = f"UPI/DR/{_upi_ref(rng)}/{s_name}/HDFC/STAFF SALARY"
            amt_p = to_paise(s_amt)
            bank_rows.append(
                {
                    "txn_ref": ref,
                    "date": sal_day.isoformat(),
                    "narration": narr,
                    "debit_paise": amt_p,
                    "credit_paise": 0,
                    "anomaly_type": None,
                    "can_message": False,
                    "expected_debit": "5500",
                    "expected_credit": "1010",
                    "counterparty": s_name,
                }
            )
            ground_truth.append(
                {
                    "txn_ref": ref,
                    "date": sal_day.isoformat(),
                    "narration": narr,
                    "expected_debit_account": "5500",
                    "expected_credit_account": "1010",
                    "expected_amount_paise": amt_p,
                    "anomaly_type": None,
                }
            )

        # Utilities: TNEB electricity + ACT FIBERNET
        eb_day = date(yr, mo, rng.randint(8, 14))
        eb_amt = round(rng.uniform(9000, 14000), 0)
        ref = next_ref("BANK")
        narr = f"UPI/DR/{_upi_ref(rng)}/TNEB/SBI/ELECTRICITY BILL"
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": eb_day.isoformat(),
                "narration": narr,
                "debit_paise": to_paise(eb_amt),
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": True,
                "expected_debit": "5200",
                "expected_credit": "1010",
                "counterparty": "TNEB",
                "msg_template": f"paid tneb electricity bill {int(eb_amt)}",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": eb_day.isoformat(),
                "narration": narr,
                "expected_debit_account": "5200",
                "expected_credit_account": "1010",
                "expected_amount_paise": to_paise(eb_amt),
                "anomaly_type": None,
            }
        )

        net_day = date(yr, mo, rng.randint(15, 20))
        ref = next_ref("BANK")
        narr = f"UPI/DR/{_upi_ref(rng)}/ACT FIBERNET/ICICI/INTERNET"
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": net_day.isoformat(),
                "narration": narr,
                "debit_paise": to_paise(1499),
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": True,
                "expected_debit": "5200",
                "expected_credit": "1010",
                "counterparty": "ACT FIBERNET",
                "msg_template": "paid act fibernet internet 1499",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": net_day.isoformat(),
                "narration": narr,
                "expected_debit_account": "5200",
                "expected_credit_account": "1010",
                "expected_amount_paise": to_paise(1499),
                "anomaly_type": None,
            }
        )

        # Monthly Coffee Beans (~₹28,000)
        bean_day = date(yr, mo, rng.randint(5, 10))
        bean_amt = round(rng.uniform(26500, 29500), 0)
        ref = next_ref("BANK")
        narr = f"NEFT/DR/COORG COFFEE ROASTERS/COFFEE BEANS INV"
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": bean_day.isoformat(),
                "narration": narr,
                "debit_paise": to_paise(bean_amt),
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": True,
                "expected_debit": "5000",
                "expected_credit": "1010",
                "counterparty": "COORG COFFEE ROASTERS",
                "msg_template": f"paid coorg coffee roasters {int(bean_amt)} for beans",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": bean_day.isoformat(),
                "narration": narr,
                "expected_debit_account": "5000",
                "expected_credit_account": "1010",
                "expected_amount_paise": to_paise(bean_amt),
                "anomaly_type": None,
            }
        )

        # Owner Drawings ₹30,000 monthly
        draw_day = date(yr, mo, rng.randint(18, 25))
        ref = next_ref("BANK")
        narr = f"UPI/DR/{_upi_ref(rng)}/GOKUL DRAWINGS/HDFC/PERSONAL"
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": draw_day.isoformat(),
                "narration": narr,
                "debit_paise": to_paise(30000),
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": False,
                "expected_debit": "3100",
                "expected_credit": "1010",
                "counterparty": "GOKUL DRAWINGS",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": draw_day.isoformat(),
                "narration": narr,
                "expected_debit_account": "3100",
                "expected_credit_account": "1010",
                "expected_amount_paise": to_paise(30000),
                "anomaly_type": None,
            }
        )

        # Instagram Ads (2x/month), Repairs (1x/month), Bank Charges (1x/month), ATM Cash Wdl (2x/month)
        for ad_d in (7, 21):
            ad_amt = round(rng.uniform(3000, 5000), 0)
            ref = next_ref("BANK")
            narr = f"POS/DR/META ADS INDIA/INSTAGRAM ADS"
            bank_rows.append(
                {
                    "txn_ref": ref,
                    "date": date(yr, mo, ad_d).isoformat(),
                    "narration": narr,
                    "debit_paise": to_paise(ad_amt),
                    "credit_paise": 0,
                    "anomaly_type": None,
                    "can_message": True,
                    "expected_debit": "5600",
                    "expected_credit": "1010",
                    "counterparty": "META ADS INDIA",
                    "msg_template": f"paid instagram ads {int(ad_amt)}",
                }
            )
            ground_truth.append(
                {
                    "txn_ref": ref,
                    "date": date(yr, mo, ad_d).isoformat(),
                    "narration": narr,
                    "expected_debit_account": "5600",
                    "expected_credit_account": "1010",
                    "expected_amount_paise": to_paise(ad_amt),
                    "anomaly_type": None,
                }
            )

        rep_amt = round(rng.uniform(1800, 4500), 0)
        ref = next_ref("BANK")
        narr = f"UPI/DR/{_upi_ref(rng)}/BALAJI ESPRESSO TECH/REPAIR"
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": date(yr, mo, rng.randint(10, 26)).isoformat(),
                "narration": narr,
                "debit_paise": to_paise(rep_amt),
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": True,
                "expected_debit": "5700",
                "expected_credit": "1010",
                "counterparty": "BALAJI ESPRESSO TECH",
                "msg_template": f"paid balaji espresso {int(rep_amt)} for repair",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": bank_rows[-1]["date"],
                "narration": narr,
                "expected_debit_account": "5700",
                "expected_credit_account": "1010",
                "expected_amount_paise": to_paise(rep_amt),
                "anomaly_type": None,
            }
        )

        # Bank charges
        ref = next_ref("BANK")
        narr = "HDFC BANK CHARGES MONTHLY SMS FEE"
        bc_amt = rng.choice([295, 354, 472, 590])
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": date(yr, mo, 27).isoformat(),
                "narration": narr,
                "debit_paise": to_paise(bc_amt),
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": False,
                "expected_debit": "5850",
                "expected_credit": "1010",
                "counterparty": "HDFC BANK CHARGES",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": bank_rows[-1]["date"],
                "narration": narr,
                "expected_debit_account": "5850",
                "expected_credit_account": "1010",
                "expected_amount_paise": to_paise(bc_amt),
                "anomaly_type": None,
            }
        )

        # Packaging (2x/month)
        for pk_d in (6, 20):
            pk_amt = round(rng.uniform(4000, 6000), 0)
            ref = next_ref("BANK")
            narr = f"CHQ/DR/ECOPACK INDIA/PACKAGING CUPS"
            bank_rows.append(
                {
                    "txn_ref": ref,
                    "date": date(yr, mo, pk_d).isoformat(),
                    "narration": narr,
                    "debit_paise": to_paise(pk_amt),
                    "credit_paise": 0,
                    "anomaly_type": None,
                    "can_message": True,
                    "expected_debit": "5400",
                    "expected_credit": "1010",
                    "counterparty": "ECOPACK INDIA",
                    "msg_template": f"paid ecopack {int(pk_amt)} for packaging",
                }
            )
            ground_truth.append(
                {
                    "txn_ref": ref,
                    "date": bank_rows[-1]["date"],
                    "narration": narr,
                    "expected_debit_account": "5400",
                    "expected_credit_account": "1010",
                    "expected_amount_paise": to_paise(pk_amt),
                    "anomaly_type": None,
                }
            )

        # Catering client payment (2x/month)
        for cl_idx in range(2):
            client = catering_clients[(mo + cl_idx) % len(catering_clients)]
            cat_amt = round(rng.uniform(15000, 32000), 0)
            ref = next_ref("BANK")
            narr = f"NEFT/CR/{client}/CATERING INVOICE SETTLEMENT"
            c_day = date(yr, mo, rng.randint(12, 26))
            bank_rows.append(
                {
                    "txn_ref": ref,
                    "date": c_day.isoformat(),
                    "narration": narr,
                    "debit_paise": 0,
                    "credit_paise": to_paise(cat_amt),
                    "anomaly_type": None,
                    "can_message": True,
                    "expected_debit": "1010",
                    "expected_credit": "4100",
                    "counterparty": client,
                    "msg_template": f"received {int(cat_amt)} from {client.split()[0].lower()} for catering invoice",
                }
            )
            ground_truth.append(
                {
                    "txn_ref": ref,
                    "date": c_day.isoformat(),
                    "narration": narr,
                    "expected_debit_account": "1010",
                    "expected_credit_account": "4100",
                    "expected_amount_paise": to_paise(cat_amt),
                    "anomaly_type": None,
                }
            )

    # Weekly items (52 weeks): Dairy, Grocery, Transport/Courier
    for w in range(52):
        w_date = start_date + timedelta(days=w * 7 + 2)
        if w_date > end_date:
            break

        # Dairy
        d_amt = round(rng.uniform(6000, 9000), 0)
        ref = next_ref("BANK")
        narr = f"UPI/DR/{_upi_ref(rng)}/AAVIN DAIRY/ICICI/WEEKLY MILK"
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": w_date.isoformat(),
                "narration": narr,
                "debit_paise": to_paise(d_amt),
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": True,
                "expected_debit": "5000",
                "expected_credit": "1010",
                "counterparty": "AAVIN DAIRY",
                "msg_template": f"paid aavin dairy {int(d_amt)} for milk",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": w_date.isoformat(),
                "narration": narr,
                "expected_debit_account": "5000",
                "expected_credit_account": "1010",
                "expected_amount_paise": to_paise(d_amt),
                "anomaly_type": None,
            }
        )

        # Grocery
        g_date = min(end_date, w_date + timedelta(days=1))
        g_amt = round(rng.uniform(12000, 18000), 0)
        ref = next_ref("BANK")
        narr = f"UPI/DR/{_upi_ref(rng)}/NILGIRIS FRESH/HDFC/GROCERY"
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": g_date.isoformat(),
                "narration": narr,
                "debit_paise": to_paise(g_amt),
                "credit_paise": 0,
                "anomaly_type": None,
                "can_message": True,
                "expected_debit": "5000",
                "expected_credit": "1010",
                "counterparty": "NILGIRIS FRESH",
                "msg_template": f"paid nilgiris {int(g_amt)} for grocery",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": g_date.isoformat(),
                "narration": narr,
                "expected_debit_account": "5000",
                "expected_credit_account": "1010",
                "expected_amount_paise": to_paise(g_amt),
                "anomaly_type": None,
            }
        )

        # Transport & Courier (3x per week = ~156 lines to reach ~900 total)
        for t_off in (0, 2, 4):
            t_date = min(end_date, w_date + timedelta(days=t_off))
            t_amt = round(rng.uniform(350, 950), 0)
            cp = rng.choice(["RAMESH TRANSPORT", "DUNZO COURIER", "PORTER LOGISTICS"])
            ref = next_ref("BANK")
            narr = f"UPI/DR/{_upi_ref(rng)}/{cp}/SBI/DELIVERY"
            bank_rows.append(
                {
                    "txn_ref": ref,
                    "date": t_date.isoformat(),
                    "narration": narr,
                    "debit_paise": to_paise(t_amt),
                    "credit_paise": 0,
                    "anomaly_type": None,
                    "can_message": True,
                    "expected_debit": "5300",
                    "expected_credit": "1010",
                    "counterparty": cp,
                    "msg_template": f"paid {cp.split()[0].lower()} {int(t_amt)} for transport",
                }
            )
            ground_truth.append(
                {
                    "txn_ref": ref,
                    "date": t_date.isoformat(),
                    "narration": narr,
                    "expected_debit_account": "5300",
                    "expected_credit_account": "1010",
                    "expected_amount_paise": to_paise(t_amt),
                    "anomaly_type": None,
                }
            )

    # --- Seeded Faults ---
    # A) 14 duplicate bank lines (spread across Dec-Oct and Nov)
    dup_candidates = [r for r in bank_rows if r["debit_paise"] > 0 and r["date"] < "2026-11-25"]
    for idx in range(14):
        orig = dup_candidates[(idx * 17) % len(dup_candidates)]
        dup_ref = next_ref("BANK-DUP")
        dup_row = dict(orig)
        dup_row["txn_ref"] = dup_ref
        dup_row["anomaly_type"] = "duplicate_bank"
        dup_row["can_message"] = False
        bank_rows.append(dup_row)
        ground_truth.append(
            {
                "txn_ref": dup_ref,
                "date": dup_row["date"],
                "narration": dup_row["narration"],
                "expected_debit_account": dup_row["expected_debit"],
                "expected_credit_account": dup_row["expected_credit"],
                "expected_amount_paise": dup_row["debit_paise"],
                "anomaly_type": "duplicate_bank",
            }
        )
        seeded_faults["duplicate_bank_lines"].append({"txn_ref": dup_ref, "duplicate_of": orig["txn_ref"], "date": dup_row["date"]})

    # B) 10 outlier expenses (8x to 15x normal)
    outlier_specs = [
        ("2026-01-14", "AAVIN DAIRY", "5000", 72000),
        ("2026-02-19", "RAMESH TRANSPORT", "5300", 12500),
        ("2026-03-22", "ECOPACK INDIA", "5400", 58000),
        ("2026-04-11", "BALAJI ESPRESSO TECH", "5700", 54000),
        ("2026-05-16", "META ADS INDIA", "5600", 48000),
        ("2026-06-23", "TNEB", "5200", 96000),
        ("2026-07-18", "DUNZO COURIER", "5300", 9800),
        ("2026-08-25", "NILGIRIS FRESH", "5000", 145000),
        ("2026-09-12", "STAPLES CHENNAI", "5400", 32000),
        ("2026-11-15", "RAMESH TRANSPORT", "5300", 11500),
    ]
    for o_date, o_cp, o_acct, o_amt in outlier_specs:
        ref = next_ref("BANK-OUT")
        narr = f"UPI/DR/{_upi_ref(rng)}/{o_cp}/HDFC/BULK ORDER"
        amt_p = to_paise(o_amt)
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": o_date,
                "narration": narr,
                "debit_paise": amt_p,
                "credit_paise": 0,
                "anomaly_type": "outlier_expense",
                "can_message": False,
                "expected_debit": o_acct,
                "expected_credit": "1010",
                "counterparty": o_cp,
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": o_date,
                "narration": narr,
                "expected_debit_account": o_acct,
                "expected_credit_account": "1010",
                "expected_amount_paise": amt_p,
                "anomaly_type": "outlier_expense",
            }
        )
        seeded_faults["outlier_expenses"].append({"txn_ref": ref, "date": o_date, "amount_paise": amt_p, "account": o_acct})

    # C) 10 ambiguous narrations (low confidence)
    ambig_specs = [
        ("2026-01-20", "UPI/DR/882311004/SURESH V/PYTM/MISC", 2400, "5900"),
        ("2026-02-14", "NEFT/DR/KUMAR ENTERPRISES/REF991", 6500, "5400"),
        ("2026-03-09", "POS/DR/CHQ CLEARANCE 4412", 3200, "5900"),
        ("2026-04-21", "UPI/DR/773129001/RAVI K/GPAY/SETTLE", 1850, "5300"),
        ("2026-05-18", "ATM CASH WDL CHENNAI ANNA NAGAR", 12000, "1000"),
        ("2026-06-27", "UPI/DR/551920112/ANAND STORES/PYTM", 4100, "5000"),
        ("2026-07-11", "IMPS/DR/901233/VENDOR PAYMENT", 5500, "5900"),
        ("2026-08-19", "UPI/DR/441239901/SHARMA/PHONEPE", 2900, "5900"),
        ("2026-11-08", "UPI/DR/661209331/GANESH TRADERS/PYTM", 4800, "5000"),
        ("2026-11-19", "NEFT/DR/UNKNOWN PARTY/INV 772", 7200, "5400"),
    ]
    for a_date, a_narr, a_amt, a_acct in ambig_specs:
        ref = next_ref("BANK-AMB")
        amt_p = to_paise(a_amt)
        bank_rows.append(
            {
                "txn_ref": ref,
                "date": a_date,
                "narration": a_narr,
                "debit_paise": amt_p,
                "credit_paise": 0,
                "anomaly_type": "ambiguous_narration",
                "can_message": False,
                "expected_debit": a_acct,
                "expected_credit": "1010",
                "counterparty": "",
            }
        )
        ground_truth.append(
            {
                "txn_ref": ref,
                "date": a_date,
                "narration": a_narr,
                "expected_debit_account": a_acct,
                "expected_credit_account": "1010",
                "expected_amount_paise": amt_p,
                "anomaly_type": "ambiguous_narration",
            }
        )
        seeded_faults["ambiguous_narrations"].append({"txn_ref": ref, "date": a_date, "narration": a_narr})

    # Sort bank rows chronologically and compute running balance starting from ₹3,00,000
    bank_rows.sort(key=lambda r: (r["date"], r["txn_ref"]))
    running_bal = to_paise(300000)
    for row in bank_rows:
        running_bal = running_bal + row["credit_paise"] - row["debit_paise"]
        row["balance_paise"] = running_bal

    # --- Owner Messages (~220 messages) ---
    msg_counter = 0

    def next_msg_ref() -> str:
        nonlocal msg_counter
        msg_counter += 1
        return f"MSG-{msg_counter:04d}"

    # 1. ~150 messages overlapping bank-paid items (for reconciliation)
    msg_eligible = [r for r in bank_rows if r.get("can_message") and r.get("msg_template")]
    rng.shuffle(msg_eligible)
    selected_overlap = msg_eligible[:150]

    # Pick 12 of these to be reconciliation mismatches (date offset up to 3 days, rounding diff, diff narration)
    mismatch_indices = set(range(12))
    for i, b_row in enumerate(selected_overlap):
        m_ref = next_msg_ref()
        m_date = b_row["date"]
        m_text = b_row["msg_template"]
        if i in mismatch_indices:
            orig_dt = date.fromisoformat(b_row["date"])
            offset = rng.choice([-2, -1, 1, 2, 3])
            shifted = min(end_date, max(start_date, orig_dt + timedelta(days=offset)))
            m_date = shifted.isoformat()
            amt_rupees = (b_row["debit_paise"] or b_row["credit_paise"]) // 100
            # slight rounding difference +/- 1 rupee or different wording
            m_text = f"sent {amt_rupees + rng.choice([-1, 1, 0])} {b_row['counterparty'].split()[0].lower()} ref"
            seeded_faults["reconciliation_mismatches"].append(
                {"msg_ref": m_ref, "bank_ref": b_row["txn_ref"], "bank_date": b_row["date"], "msg_date": m_date}
            )
        messages.append(
            {
                "txn_ref": m_ref,
                "date": m_date,
                "text": m_text,
                "linked_bank_ref": b_row["txn_ref"],
            }
        )

    # 2. Cash-only messages (~56 messages)
    cash_templates = [
        ("bought milk {amt} cash", "5000", (280, 650)),
        ("paid ramesh {amt} cash for transport", "5300", (200, 600)),
        ("bought sugar and coffee filter {amt} cash", "5000", (350, 900)),
        ("paid courier {amt} cash", "5300", (120, 400)),
        ("bought tissue napkins {amt} cash", "5400", (250, 550)),
        ("paid plumber {amt} cash for sink repair", "5700", (400, 1200)),
    ]
    for c_i in range(56):
        c_date = (start_date + timedelta(days=(c_i * 6 + 3) % num_days)).isoformat()
        tmpl, acct, (lo, hi) = cash_templates[c_i % len(cash_templates)]
        amt = rng.randint(lo, hi)
        m_ref = next_msg_ref()
        text = tmpl.format(amt=amt)
        messages.append({"txn_ref": m_ref, "date": c_date, "text": text, "linked_bank_ref": None})
        ground_truth.append(
            {
                "txn_ref": m_ref,
                "date": c_date,
                "narration": text,
                "expected_debit_account": acct,
                "expected_credit_account": "1000",
                "expected_amount_paise": to_paise(amt),
                "anomaly_type": None,
            }
        )

    # 3. 6 duplicate messages
    for d_i in range(6):
        orig_m = messages[d_i * 10]
        m_ref = next_msg_ref()
        messages.append(
            {
                "txn_ref": m_ref,
                "date": orig_m["date"],
                "text": orig_m["text"],
                "linked_bank_ref": orig_m["linked_bank_ref"],
            }
        )
        seeded_faults["duplicate_messages"].append({"txn_ref": m_ref, "duplicate_of": orig_m["txn_ref"]})

    # 4. 8 messy / typo / Tanglish messages
    messy_msgs = [
        ("2026-02-11", "paal vangi 420 cash", "5000"),
        ("2026-03-15", "ramesh auto 350rs kuduthen", "5300"),
        ("2026-04-08", "eb bill 11200 kattiyachu", "5200"),
        ("2026-05-20", "sambalam advance 5k arjun", "5500"),
        ("2026-07-04", "coffebeans 2.5k cash bought", "5000"),
        ("2026-09-10", "shop vaadagai 45k neft", "5100"),
        ("2026-11-05", "paal dairy 480 cash", "5000"),
        ("2026-11-12", "repair espresso 1.8k", "5700"),
    ]
    for m_date, m_text, m_acct in messy_msgs:
        m_ref = next_msg_ref()
        messages.append({"txn_ref": m_ref, "date": m_date, "text": m_text, "linked_bank_ref": None})
        seeded_faults["messy_typo_messages"].append({"txn_ref": m_ref, "date": m_date, "text": m_text, "expected_account": m_acct})

    messages.sort(key=lambda m: (m["date"], m["txn_ref"]))

    # --- Write bank_statement.csv and november_bank_statement.csv ---
    bank_csv_path = out / "bank_statement.csv"
    nov_bank_csv_path = out / "november_bank_statement.csv"
    fieldnames = ["date", "narration", "debit", "credit", "balance"]

    for path, subset in [
        (bank_csv_path, bank_rows),
        (nov_bank_csv_path, [r for r in bank_rows if r["date"] >= "2026-11-01"]),
    ]:
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in subset:
                writer.writerow(
                    {
                        "date": r["date"],
                        "narration": r["narration"],
                        "debit": f"{r['debit_paise'] / 100:.2f}",
                        "credit": f"{r['credit_paise'] / 100:.2f}",
                        "balance": f"{r['balance_paise'] / 100:.2f}",
                    }
                )

    # --- Write owner_messages.jsonl and november_messages.jsonl ---
    msg_path = out / "owner_messages.jsonl"
    nov_msg_path = out / "november_messages.jsonl"
    for path, subset in [
        (msg_path, messages),
        (nov_msg_path, [m for m in messages if m["date"] >= "2026-11-01"]),
    ]:
        with path.open("w", encoding="utf-8") as f:
            for m in subset:
                f.write(json.dumps(m, ensure_ascii=False) + "\n")

    # --- Write budgets.csv ---
    monthly_budgets_rupees = {
        "5000": 150000,
        "5100": 45000,
        "5200": 13500,
        "5300": 8500,
        "5400": 11000,
        "5500": 110000,
        "5600": 8000,
        "5700": 3500,
        "5850": 500,
        "5900": 2500,
    }
    budgets_path = out / "budgets.csv"
    with budgets_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["month", "account_code", "amount_paise"])
        writer.writeheader()
        for yr, mo in months:
            m_str = f"{yr}-{mo:02d}"
            for code, r_amt in monthly_budgets_rupees.items():
                writer.writerow({"month": m_str, "account_code": code, "amount_paise": to_paise(r_amt)})

    # --- Write ground_truth.jsonl & seeded_faults.json ---
    gt_path = out / "ground_truth.jsonl"
    with gt_path.open("w", encoding="utf-8") as f:
        for gt in ground_truth:
            f.write(json.dumps(gt, ensure_ascii=False) + "\n")

    faults_path = out / "seeded_faults.json"
    faults_path.write_text(json.dumps(seeded_faults, indent=2), encoding="utf-8")

    # --- Generate 10 synthetic receipt PNGs + sidecars ---
    receipt_paths = generate_receipts(out / "receipts")

    summary = {
        "seed": seed,
        "bank_lines": len(bank_rows),
        "november_bank_lines": sum(1 for r in bank_rows if r["date"] >= "2026-11-01"),
        "messages": len(messages),
        "november_messages": sum(1 for m in messages if m["date"] >= "2026-11-01"),
        "ground_truth_rows": len(ground_truth),
        "receipts": len(receipt_paths),
        "fault_counts": {k: len(v) for k, v in seeded_faults.items()},
    }
    return summary


if __name__ == "__main__":
    info = generate_all()
    print(json.dumps(info, indent=2))
