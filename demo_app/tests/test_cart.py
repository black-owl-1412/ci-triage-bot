from decimal import Decimal

import pytest

from shop.cart import Cart


@pytest.fixture(autouse=True)
def default_settings(monkeypatch):
    monkeypatch.delenv("SHOP_TAX_RATE", raising=False)
    monkeypatch.delenv("SHOP_CURRENCY", raising=False)


def test_subtotal_counts_quantity():
    cart = Cart()
    cart.add("book", "12.50", 2)
    cart.add("pen", 1.2)
    assert cart.subtotal() == Decimal("26.20")


def test_total_applies_discount_then_tax():
    cart = Cart()
    cart.add("book", "12.50", 2)
    assert cart.total(discount_percent=10) == Decimal("27.00")


def test_empty_cart_totals_zero():
    assert Cart().total() == Decimal("0.00")


def test_quantity_must_be_positive():
    with pytest.raises(ValueError):
        Cart().add("book", 10, 0)


def test_tax_rate_from_env(monkeypatch):
    monkeypatch.setenv("SHOP_TAX_RATE", "0.10")
    cart = Cart()
    cart.add("book", 10)
    assert cart.total() == Decimal("11.00")
