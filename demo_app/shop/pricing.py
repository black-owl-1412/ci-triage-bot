"""Money helpers. All amounts are Decimal, rounded to cents."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def to_money(value) -> Decimal:
    """Convert an int, float, str or Decimal to a Decimal rounded to cents."""
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def apply_discount(price, percent) -> Decimal:
    """Return the price after taking `percent` off."""
    if not 0 <= percent <= 100:
        raise ValueError(f"discount must be between 0 and 100, got {percent}")
    remaining = (Decimal(100) - Decimal(str(percent))) / Decimal(100)
    return to_money(Decimal(str(price)) * remaining)


def add_tax(price, rate) -> Decimal:
    """Return the price with tax added. `rate` is a fraction, e.g. 0.20 for 20%."""
    return to_money(Decimal(str(price)) * (Decimal(1) + Decimal(str(rate))))
