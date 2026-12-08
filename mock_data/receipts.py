"""Synthetic receipt PNG + sidecar JSON generator using Pillow (P2)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List

from PIL import Image, ImageDraw, ImageFont


SAMPLE_RECEIPTS: List[Dict] = [
    {
        "filename": "receipt_01_aavin.png",
        "date": "2026-11-04",
        "vendor": "AAVIN DAIRY",
        "items": [("Full Cream Milk 40L", "2,400.00"), ("Curd & Butter", "1,200.00")],
        "subtotal": "3,600.00",
        "gst": "180.00",
        "total": "3,780.00",
        "tax_rate": 0.05,
        "account_code": "5000",
        "payment_mode": "CASH",
    },
    {
        "filename": "receipt_02_ecopack.png",
        "date": "2026-11-07",
        "vendor": "ECOPACK INDIA",
        "items": [("Kraft Coffee Cups 1000pc", "3,200.00"), ("Paper Straws", "800.00")],
        "subtotal": "4,000.00",
        "gst": "720.00",
        "total": "4,720.00",
        "tax_rate": 0.18,
        "account_code": "5400",
        "payment_mode": "BANK",
    },
    {
        "filename": "receipt_03_balaji_repair.png",
        "date": "2026-11-10",
        "vendor": "BALAJI ESPRESSO TECH",
        "items": [("Boiler Gasket Replacement", "1,800.00"), ("Service Charge", "700.00")],
        "subtotal": "2,500.00",
        "gst": "450.00",
        "total": "2,950.00",
        "tax_rate": 0.18,
        "account_code": "5700",
        "payment_mode": "BANK",
    },
    {
        "filename": "receipt_04_nilgiris.png",
        "date": "2026-11-12",
        "vendor": "NILGIRIS FRESH",
        "items": [("Fresh Produce & Herbs", "4,500.00"), ("Cheese & Cream", "3,500.00")],
        "subtotal": "8,000.00",
        "gst": "400.00",
        "total": "8,400.00",
        "tax_rate": 0.05,
        "account_code": "5000",
        "payment_mode": "BANK",
    },
    {
        "filename": "receipt_05_coorg_beans.png",
        "date": "2026-11-14",
        "vendor": "COORG COFFEE ROASTERS",
        "items": [("Arabica Medium Roast 25kg", "26,000.00")],
        "subtotal": "26,000.00",
        "gst": "1,300.00",
        "total": "27,300.00",
        "tax_rate": 0.05,
        "account_code": "5000",
        "payment_mode": "BANK",
    },
    {
        "filename": "receipt_06_staples.png",
        "date": "2026-11-16",
        "vendor": "STAPLES CHENNAI",
        "items": [("Thermal POS Rolls", "900.00"), ("A4 Paper & Pens", "600.00")],
        "subtotal": "1,500.00",
        "gst": "270.00",
        "total": "1,770.00",
        "tax_rate": 0.18,
        "account_code": "5400",
        "payment_mode": "CASH",
    },
    {
        "filename": "receipt_07_indianoil.png",
        "date": "2026-11-18",
        "vendor": "INDIAN OIL",
        "items": [("Delivery Scooter Fuel", "850.00")],
        "subtotal": "850.00",
        "gst": "0.00",
        "total": "850.00",
        "tax_rate": 0.0,
        "account_code": "5300",
        "payment_mode": "CASH",
    },
    {
        "filename": "receipt_08_printzone.png",
        "date": "2026-11-20",
        "vendor": "PRINTZONE CHENNAI",
        "items": [("Winter Menu Flyers 500pc", "2,000.00")],
        "subtotal": "2,000.00",
        "gst": "360.00",
        "total": "2,360.00",
        "tax_rate": 0.18,
        "account_code": "5600",
        "payment_mode": "BANK",
    },
    {
        "filename": "receipt_09_act.png",
        "date": "2026-11-22",
        "vendor": "ACT FIBERNET",
        "items": [("Cafe Broadband Monthly", "1,270.00")],
        "subtotal": "1,270.00",
        "gst": "229.00",
        "total": "1,499.00",
        "tax_rate": 0.18,
        "account_code": "5200",
        "payment_mode": "BANK",
    },
    {
        "filename": "receipt_10_murugan.png",
        "date": "2026-11-25",
        "vendor": "SRI MURUGAN BAKERS",
        "items": [("Croissants & Brioche Buns", "3,200.00")],
        "subtotal": "3,200.00",
        "gst": "160.00",
        "total": "3,360.00",
        "tax_rate": 0.05,
        "account_code": "5000",
        "payment_mode": "CASH",
    },
]


def generate_receipts(output_dir: Path) -> List[Path]:
    """Create 10 synthetic receipt PNGs and sidecar JSON files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    font = ImageFont.load_default()
    created: List[Path] = []

    for rec in SAMPLE_RECEIPTS:
        img = Image.new("RGB", (460, 420), color=(252, 250, 244))
        draw = ImageDraw.Draw(img)

        draw.rectangle([10, 10, 449, 409], outline=(11, 37, 69), width=2)
        y = 26
        draw.text((24, y), "TAX INVOICE / RECEIPT", fill=(19, 168, 158), font=font)
        y += 24
        draw.text((24, y), rec["vendor"], fill=(11, 37, 69), font=font)
        y += 20
        draw.text((24, y), f"Date: {rec['date']}", fill=(40, 40, 40), font=font)
        y += 20
        draw.line([(24, y), (434, y)], fill=(180, 180, 180), width=1)
        y += 14

        for item_name, item_price in rec["items"]:
            draw.text((24, y), item_name, fill=(20, 20, 20), font=font)
            draw.text((340, y), f"INR {item_price}", fill=(20, 20, 20), font=font)
            y += 22

        y += 10
        draw.line([(24, y), (434, y)], fill=(180, 180, 180), width=1)
        y += 14
        draw.text((24, y), f"Subtotal:", fill=(40, 40, 40), font=font)
        draw.text((340, y), f"INR {rec['subtotal']}", fill=(40, 40, 40), font=font)
        y += 20
        draw.text((24, y), f"GST ({int(rec['tax_rate']*100)}%):", fill=(40, 40, 40), font=font)
        draw.text((340, y), f"INR {rec['gst']}", fill=(40, 40, 40), font=font)
        y += 22
        draw.text((24, y), "TOTAL:", fill=(11, 37, 69), font=font)
        draw.text((340, y), f"INR {rec['total']}", fill=(11, 37, 69), font=font)
        y += 30
        draw.text((24, y), f"Paid via: {rec['payment_mode']}", fill=(90, 90, 90), font=font)

        png_path = output_dir / rec["filename"]
        img.save(png_path)

        sidecar = {
            "simulated": True,
            "date": rec["date"],
            "vendor": rec["vendor"],
            "subtotal_rupees": float(rec["subtotal"].replace(",", "")),
            "gst_rupees": float(rec["gst"].replace(",", "")),
            "total_rupees": float(rec["total"].replace(",", "")),
            "tax_rate": rec["tax_rate"],
            "account_code": rec["account_code"],
            "payment_mode": rec["payment_mode"],
            "narration": f"Receipt from {rec['vendor']} ({', '.join(i[0] for i in rec['items'])})",
        }
        json_path = png_path.with_suffix(".json")
        json_path.write_text(json.dumps(sidecar, indent=2), encoding="utf-8")
        created.append(png_path)

    return created
