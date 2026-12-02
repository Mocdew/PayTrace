"""Banking calendar: business days, holidays and the daily cut-off."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

# Generic bank holidays inside the demo period.
HOLIDAYS = {
    date(2026, 7, 3),
    date(2026, 9, 7),
    date(2026, 10, 12),
    date(2026, 11, 11),
    date(2026, 11, 26),
}

OPEN = time(8, 0)
CUTOFF = time(15, 0)  # transfers sent after this go out next business day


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
    """When a bank actually starts working on a transfer submitted at ``dt``."""
    d = dt.date()
    if is_business_day(d):
        if dt.time() < OPEN:
            return datetime.combine(d, OPEN)
        if dt.time() < CUTOFF:
            return dt
    return datetime.combine(next_business_day(d), OPEN)
