"""Exact INR amounts in integer paise, statutory rounding and Indian digit grouping."""

from __future__ import annotations

import re
from decimal import Decimal, ROUND_HALF_UP

_AMOUNT = re.compile(r"^-?(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")


def paise(value: str | int | Decimal) -> int:
    """Parse a decimal string, int or Decimal with at most two decimals. Floats are refused."""
    if isinstance(value, bool) or isinstance(value, float):
        raise TypeError("Monetary amounts must not be binary floats or booleans.")
    if isinstance(value, int):
        return value * 100
    text = format(value, "f") if isinstance(value, Decimal) else str(value).strip()
    if not _AMOUNT.fullmatch(text):
        raise ValueError(f"Not an exact INR amount with at most two decimals: {text!r}")
    scaled = Decimal(text) * 100
    if scaled != scaled.to_integral_value():
        raise ValueError("More than two decimal places.")
    return int(scaled)


def rupees_str(value_paise: int) -> str:
    """Render paise as a plain decimal string with two places, e.g. ``123456`` -> ``"1234.56"``."""
    sign = "-" if value_paise < 0 else ""
    whole, fraction = divmod(abs(value_paise), 100)
    return f"{sign}{whole}.{fraction:02d}"


def round_288(value_paise: int) -> int:
    """Sections 288A and 288B: ignore paise, then round the rupee figure to the nearest ten
    (a last digit of five or more goes up). Negative inputs round their magnitude. Returns paise."""
    sign = -1 if value_paise < 0 else 1
    whole_rupees = abs(value_paise) // 100
    return sign * ((whole_rupees + 5) // 10 * 10) * 100


def round_rupee_half_up(value_paise: int) -> int:
    """Excel ``ROUND(x, 0)`` style rounding (half away from zero) to whole rupees. Returns paise."""
    sign = -1 if value_paise < 0 else 1
    whole, fraction = divmod(abs(value_paise), 100)
    return sign * (whole + (1 if fraction >= 50 else 0)) * 100


def excel_round_tens(value_paise: int) -> int:
    """Excel ``ROUND(x, -1)``: half away from zero on the full value including paise. Returns paise."""
    amount = Decimal(value_paise) / 100
    rounded = (amount / 10).quantize(Decimal(1), rounding=ROUND_HALF_UP) * 10
    return int(rounded * 100)


def percent_of(value_paise: int, numerator: int, denominator: int = 100) -> tuple[int, int]:
    """Exact ``value * numerator / denominator`` as (whole paise, remainder over denominator)."""
    return divmod(value_paise * numerator, denominator)


def indian_grouping(whole: int) -> str:
    """Group digits in the Indian system: 12345678 -> '1,23,45,678'."""
    digits = str(abs(whole))
    if len(digits) <= 3:
        grouped = digits
    else:
        head, tail = digits[:-3], digits[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        grouped = ",".join(pairs + [tail])
    return ("-" if whole < 0 else "") + grouped


def format_inr(value: Decimal | None, *, symbol: str = "\u20b9", decimals: bool = True) -> str:
    """Format an exact amount with Indian grouping. ``None`` is never shown as zero."""
    if value is None:
        return "Not available"
    total = paise(value)
    sign = "-" if total < 0 else ""
    whole, fraction = divmod(abs(total), 100)
    text = indian_grouping(whole)
    if decimals:
        text += f".{fraction:02d}"
    elif fraction:
        raise ValueError("Whole-rupee formatting requested for an amount with paise.")
    return f"{sign}{symbol}{text}" if symbol else f"{sign}{text}"
