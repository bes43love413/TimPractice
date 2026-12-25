"""Percentages and displayed averages used by reports."""
from decimal import Decimal, ROUND_HALF_UP


def share_percent(count, answered):
    """Round 100 * count / answered to one decimal, with a genuine empty denominator."""
    if not answered:
        return None
    return ((2000 * count + answered) // (2 * answered)) / 10


def display_average(value):
    if value is None:
        return None
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
