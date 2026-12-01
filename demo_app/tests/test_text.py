import pytest

from shop.text import format_price, slugify


@pytest.mark.parametrize(
    ("text", "expected"),
    [("Café Crème 250g", "cafe-creme-250g"), ("  Hello,   World!  ", "hello-world"), ("", "")],
)
def test_slugify(text, expected):
    assert slugify(text) == expected


def test_format_price_known_currency():
    assert format_price(1234.5, "EUR") == "€1,234.50"


def test_format_price_unknown_currency():
    assert format_price(3, "MAD") == "MAD 3.00"
