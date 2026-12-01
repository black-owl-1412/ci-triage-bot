"""A shopping cart that totals line items with discount and tax."""

from dataclasses import dataclass, field
from decimal import Decimal

from shop.config import get_settings
from shop.pricing import add_tax, apply_discount, to_money


@dataclass
class LineItem:
    sku: str
    unit_price: Decimal
    quantity: int = 1

    def __post_init__(self):
        if self.quantity < 1:
            raise ValueError(f"quantity must be at least 1, got {self.quantity}")

    @property
    def line_total(self) -> Decimal:
        return self.unit_price * self.quantity


@dataclass
class Cart:
    items: list[LineItem] = field(default_factory=list)

    def add(self, sku: str, unit_price, quantity: int = 1) -> None:
        self.items.append(LineItem(sku, to_money(unit_price), quantity))

    def subtotal(self) -> Decimal:
        return to_money(sum((item.line_total for item in self.items), Decimal(0)))

    def total(self, discount_percent=0) -> Decimal:
        settings = get_settings()
        discounted = apply_discount(self.subtotal(), discount_percent)
        return add_tax(discounted, settings.tax_rate)
