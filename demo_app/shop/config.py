"""Runtime settings, read from environment variables."""

import os
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Settings:
    currency: str
    vat_rate: Decimal


def get_settings() -> Settings:
    return Settings(
        currency=os.environ.get("SHOP_CURRENCY", "EUR"),
        vat_rate=Decimal(os.environ.get("SHOP_TAX_RATE", "0.20")),
    )
