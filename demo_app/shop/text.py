"""Text helpers for product pages."""

import re
import unicodedata

from shop.pricing import to_money

CURRENCY_SYMBOLS = {"EUR": "€", "USD": "$", "GBP": "£"}


def slugify(text: str) -> str:
    """Turn 'Café Crème 250g' into 'cafe-creme-250g'."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", ascii_text).strip("-").lower()


def format_price(amount, currency: str) -> str:
    """Format 1234.5 as '€1,234.50'. Unknown currencies use the code as a prefix."""
    symbol = CURRENCY_SYMBOLS.get(currency, f"{currency} ")
    return f"{symbol}{to_money(amount):,.2f}"
