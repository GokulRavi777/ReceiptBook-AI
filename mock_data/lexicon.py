"""Counterparty lexicon, keyword mappings, and narration templates for Brew & Bites Café."""

from __future__ import annotations

from typing import Dict, List, Tuple

# Counterparty -> (account_code, category_label, default_gst_rate)
COUNTERPARTIES: Dict[str, Tuple[str, str, float]] = {
    # Raw Materials (5000) - 5% GST
    "AAVIN DAIRY": ("5000", "Dairy", 0.05),
    "HATSUN AGRO": ("5000", "Dairy", 0.05),
    "NILGIRIS FRESH": ("5000", "Grocery", 0.05),
    "METRO CASH CARRY": ("5000", "Grocery", 0.05),
    "KAVERI TRADERS": ("5000", "Grocery", 0.05),
    "COORG COFFEE ROASTERS": ("5000", "Coffee Beans", 0.05),
    "CHIKMAGALUR BEANS": ("5000", "Coffee Beans", 0.05),
    "SRI MURUGAN BAKERS": ("5000", "Bakery Supplies", 0.05),
    "CHENNAI WHOLESALE MART": ("5000", "Grocery", 0.05),
    "MADURAI SPICE HOUSE": ("5000", "Ingredients", 0.05),
    # Rent (5100) - 0%
    "LAKSHMI PROPERTIES": ("5100", "Rent", 0.0),
    # Utilities (5200) - 18% GST
    "TNEB": ("5200", "Electricity", 0.18),
    "TANGEDCO": ("5200", "Electricity", 0.18),
    "ACT FIBERNET": ("5200", "Internet", 0.18),
    "AIRTEL BUSINESS": ("5200", "Internet", 0.18),
    "METRO WATER": ("5200", "Water", 0.0),
    # Travel and Transport (5300) - 0%
    "RAMESH TRANSPORT": ("5300", "Transport", 0.0),
    "DUNZO COURIER": ("5300", "Courier", 0.0),
    "PORTER LOGISTICS": ("5300", "Delivery", 0.0),
    "INDIAN OIL": ("5300", "Fuel", 0.0),
    "FASTAG RECHARGE": ("5300", "Travel", 0.0),
    # Kitchen and Office Supplies (5400) - 18% GST
    "ECOPACK INDIA": ("5400", "Packaging", 0.18),
    "KRAFTBOX SUPPLIES": ("5400", "Packaging", 0.18),
    "STAPLES CHENNAI": ("5400", "Office Supplies", 0.18),
    "PRESTIGE KITCHENWARE": ("5400", "Kitchen Supplies", 0.18),
    # Salaries and Wages (5500) - 0%
    "KARTHIK S": ("5500", "Staff Salary", 0.0),
    "PRIYA M": ("5500", "Staff Salary", 0.0),
    "ARJUN K": ("5500", "Staff Salary", 0.0),
    "DIVYA R": ("5500", "Staff Salary", 0.0),
    # Marketing (5600) - 18% GST
    "META ADS INDIA": ("5600", "Instagram Ads", 0.18),
    "INSTAGRAM ADS": ("5600", "Instagram Ads", 0.18),
    "GOOGLE ADS": ("5600", "Online Ads", 0.18),
    "PRINTZONE CHENNAI": ("5600", "Flyers", 0.18),
    # Repairs and Maintenance (5700) - 18% GST
    "BALAJI ESPRESSO TECH": ("5700", "Machine Repair", 0.18),
    "COOLTECH AC SERVICE": ("5700", "AC Maintenance", 0.18),
    "KUMAR PLUMBING": ("5700", "Plumbing", 0.18),
    # Bank Charges (5850) - 0%
    "HDFC BANK CHARGES": ("5850", "Bank Fee", 0.0),
    "SMS ALERT FEE": ("5850", "Bank Fee", 0.0),
    # Owner Drawings (3100) - 0%
    "GOKUL DRAWINGS": ("3100", "Owner Drawings", 0.0),
    # Sales / Settlements (4000) - 5% GST
    "PAYTM SETTLEMENT": ("4000", "Daily Sales", 0.05),
    "POS SETTLEMENT": ("4000", "Daily Sales", 0.05),
    "RAZORPAY SETTLEMENT": ("4000", "Daily Sales", 0.05),
    # Catering Clients (1200 AR / 4100 Catering Sales)
    "ZENITH TECH PVT LTD": ("4100", "Catering", 0.05),
    "ORCHID SCHOOL": ("4100", "Catering", 0.05),
    "KAVYA EVENTS": ("4100", "Catering", 0.05),
}

# Keyword -> (account_code, default_gst_rate)
KEYWORDS: List[Tuple[str, str, float]] = [
    ("milk", "5000", 0.05),
    ("dairy", "5000", 0.05),
    ("paal", "5000", 0.05),  # Tanglish
    ("grocery", "5000", 0.05),
    ("coffee", "5000", 0.05),
    ("beans", "5000", 0.05),
    ("sugar", "5000", 0.05),
    ("bakery", "5000", 0.05),
    ("flour", "5000", 0.05),
    ("veggies", "5000", 0.05),
    ("rent", "5100", 0.0),
    ("landlord", "5100", 0.0),
    ("vaadagai", "5100", 0.0),  # Tanglish
    ("electricity", "5200", 0.18),
    ("eb bill", "5200", 0.18),
    ("tneb", "5200", 0.18),
    ("internet", "5200", 0.18),
    ("wifi", "5200", 0.18),
    ("water", "5200", 0.0),
    ("transport", "5300", 0.0),
    ("courier", "5300", 0.0),
    ("auto", "5300", 0.0),
    ("petrol", "5300", 0.0),
    ("delivery", "5300", 0.0),
    ("packaging", "5400", 0.18),
    ("cups", "5400", 0.18),
    ("napkins", "5400", 0.18),
    ("stationery", "5400", 0.18),
    ("supplies", "5400", 0.18),
    ("salary", "5500", 0.0),
    ("wages", "5500", 0.0),
    ("staff", "5500", 0.0),
    ("sambalam", "5500", 0.0),  # Tanglish
    ("instagram", "5600", 0.18),
    ("meta ads", "5600", 0.18),
    ("marketing", "5600", 0.18),
    ("ads", "5600", 0.18),
    ("repair", "5700", 0.18),
    ("maintenance", "5700", 0.18),
    ("service", "5700", 0.18),
    ("plumbing", "5700", 0.18),
    ("bank charge", "5850", 0.0),
    ("sms fee", "5850", 0.0),
    ("drawings", "3100", 0.0),
    ("personal", "3100", 0.0),
    ("catering", "4100", 0.05),
    ("invoice", "1200", 0.0),
    ("settlement", "4000", 0.05),
    ("sales", "4000", 0.05),
]
