"""Canonical minor-currency (integer cents) conversion helpers using Decimal."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

CENTS_PER_USD = Decimal("100")
CENTS_PER_K_USD = Decimal("100000")


def cents_to_usd(cents: int) -> float:
    """Convert integer cents to exact USD rounded to 2 decimal places."""
    return float((Decimal(cents) / CENTS_PER_USD).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def cents_to_k_usd(cents: int) -> float:
    """Convert integer cents to thousands of USD ($k) for charts."""
    return float((Decimal(cents) / CENTS_PER_K_USD).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP))


def format_usd(cents: int) -> str:
    """Format integer cents as human-readable USD currency string."""
    val = Decimal(cents) / CENTS_PER_USD
    return f"${val:,.2f}"
