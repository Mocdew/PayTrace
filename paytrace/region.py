"""Where the demo world is set: a small online shop in Nigeria.

Provider names, currency, reference formats and fees live here so the simulator,
the agent, the Protect checks and the screens all agree.

The bank and fintech names are real, to make the demo feel familiar. Everything
that happens to them (transactions, outages, failed transfers, receipts) is
invented by the simulator and says nothing about how these companies actually
perform.
"""
from __future__ import annotations

import re
from datetime import datetime

COUNTRY = "Nigeria"
CURRENCY = "NGN"
SYMBOL = "₦"
BUSINESS = "Demo Shop"

HOME_BANK = "GTBank"          # the shop's own bank account
GATEWAY = "Paystack"          # card payments, settled to GTBank the next business day
WALLET = "OPay"               # wallet payments by phone number
OTHER_BANKS = ["Access Bank", "Zenith Bank", "First Bank", "UBA", "Fidelity Bank"]
PROVIDER = {"bank": HOME_BANK, "gateway": GATEWAY, "wallet": WALLET}

# NIBSS institution codes: the first six digits of every NIP session ID.
BANK_CODES = {
    "GTBank": "000013",
    "Access Bank": "000014",
    "Zenith Bank": "000015",
    "First Bank": "000016",
    "UBA": "000004",
    "Fidelity Bank": "000007",
}
CODE_BANK = {v: k for k, v in BANK_CODES.items()}

# NIP session ID: sending bank's code (6) + date and time YYMMDDHHMMSS (12) + 12 digits = 30 digits.
SESSION_ID = re.compile(r"\d{30}")
SESSION_DESC = "30 digits: the sending bank's 6-digit NIBSS code, the date and time (YYMMDDHHMMSS), then 12 digits"
WALLET_REF = re.compile(r"\d{20}")
WALLET_REF_DESC = "20 digits, starting with the date and time (YYMMDDHHMMSS)"
CHARGE_REF = re.compile(r"(?i)T\d{15}")
SETTLEMENT_REF = re.compile(r"(?i)STL\d{9}")

# What the sender's bank charges for an NIP transfer (₦10 / ₦25 / ₦50 plus 7.5% VAT). When a customer
# subtracts it from what they send, the shop receives exactly this much less.
NIP_FEES = (10.75, 26.88, 53.75)


def money(x: float) -> str:
    return f"-{SYMBOL}{-x:,.2f}" if x < 0 else f"{SYMBOL}{x:,.2f}"


def session_date(ref: str) -> datetime | None:
    """The date and time inside an NIP session ID."""
    try:
        return datetime.strptime(ref[6:18], "%y%m%d%H%M%S")
    except ValueError:
        return None
