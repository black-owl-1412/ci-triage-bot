from decimal import Decimal

import pytest

from shop.pricing import add_tax, apply_discount, to_money


def test_to_money_rounds_half_up():
    assert to_money("2.675") == Decimal("2.68")
    assert to_money(3) == Decimal("3.00")


@pytest.mark.parametrize(
    ("price", "percent", "expected"),
    [(100, 0, "100.00"), (100, 25, "75.00"), ("19.99", 10, "17.99"), (50, 100, "0.00")],
)
def test_apply_discount(price, percent, expected):
    assert apply_discount(price, percent) == Decimal(expected)


@pytest.mark.parametrize("percent", [-1, 101])
def test_apply_discount_rejects_out_of_range(percent):
    with pytest.raises(ValueError):
        apply_discount(10, percent)


def test_add_tax():
    assert add_tax("10.00", "0.20") == Decimal("12.00")
