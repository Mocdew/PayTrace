"""Banking calendar for Nigeria: business days and public holidays.

NIP (NIBSS Instant Payments) transfers run 24 hours a day, 7 days a week, so a
transfer starts the moment it's sent. Business days still matter for Paystack
settlements and for anything a person at the bank has to do (recalls, checks).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

# Nigerian public holidays inside the demo period. Id el Maulud follows the moon; the government
# announces the exact date each year, so this one is approximate.
HOLIDAYS = {
    date(2026, 6, 12),   # Democracy Day
    date(2026, 8, 26),   # Id el Maulud (approximate)
    date(2026, 10, 1),   # Independence Day
}


def is_business_day(d: date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def next_business_day(d: date) -> date:
    d += timedelta(days=1)
    while not is_business_day(d):
        d += timedelta(days=1)
    return d


def add_business_days(d: date, n: int) -> date:
    for _ in range(n):
        d = next_business_day(d)
    return d


def processing_start(dt: datetime) -> datetime:
    """When the banking network starts working on a transfer sent at ``dt``: immediately (NIP is 24/7)."""
    return dt
