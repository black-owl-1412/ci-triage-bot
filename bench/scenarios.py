"""Catalog of deliberately broken commits against demo_app/.

Each scenario is a small edit to the demo app plus the ground truth a good
triage should reach: the failure category, the file(s) to fix, and the root
cause in one sentence. The triage bot never sees these labels; it only gets
the CI log and the diff, exactly like it would on a real pull request.
"""

from dataclasses import dataclass, field

from triage.categories import CATEGORIES

__all__ = ["CATEGORIES", "SCENARIOS", "Edit", "Scenario"]


@dataclass(frozen=True)
class Edit:
    file: str
    find: str
    replace: str


@dataclass(frozen=True)
class Scenario:
    id: str
    category: str
    title: str
    root_cause: str
    culprit_files: tuple[str, ...]
    edits: tuple[Edit, ...]
    # A correct explanation mentions at least one of these (case-insensitive).
    evidence: tuple[str, ...] = ()
    flaky: bool = False
    # "tuned": used while writing the prompt and baseline rules. "heldout": added after both were frozen.
    split: str = "tuned"
    tags: tuple[str, ...] = field(default=())


SCENARIOS: tuple[Scenario, ...] = (
    # --- lint -----------------------------------------------------------------
    Scenario(
        id="01-lint-unused-import",
        category="lint",
        title="Add JSON export helper (unfinished)",
        root_cause="`import json` was added to shop/pricing.py but never used (ruff F401).",
        culprit_files=("shop/pricing.py",),
        evidence=("json",),
        edits=(
            Edit(
                "shop/pricing.py",
                "from decimal import ROUND_HALF_UP, Decimal\n",
                "import json\nfrom decimal import ROUND_HALF_UP, Decimal\n",
            ),
        ),
    ),
    Scenario(
        id="02-lint-unused-variable",
        category="lint",
        title="Prepare multi-currency totals",
        root_cause="Local variable `currency` in Cart.total is assigned but never used (ruff F841).",
        culprit_files=("shop/cart.py",),
        evidence=("currency",),
        edits=(
            Edit(
                "shop/cart.py",
                "        settings = get_settings()\n",
                "        settings = get_settings()\n        currency = settings.currency\n",
            ),
        ),
    ),
    Scenario(
        id="03-lint-none-comparison",
        category="lint",
        title="Handle None in slugify",
        root_cause="slugify compares `text == None` instead of `text is None` (ruff E711).",
        culprit_files=("shop/text.py",),
        evidence=("None",),
        edits=(
            Edit(
                "shop/text.py",
                '    """Turn \'Café Crème 250g\' into \'cafe-creme-250g\'."""\n',
                '    """Turn \'Café Crème 250g\' into \'cafe-creme-250g\'."""\n'
                '    if text == None:\n        return ""\n',
            ),
        ),
    ),
    Scenario(
        id="04-lint-bare-except",
        category="lint",
        title="Fall back to default tax rate on bad input",
        root_cause="get_settings uses a bare `except:` clause (ruff E722).",
        culprit_files=("shop/config.py",),
        evidence=("bare", "except:"),
        edits=(
            Edit(
                "shop/config.py",
                "def get_settings() -> Settings:\n"
                "    return Settings(\n"
                '        currency=os.environ.get("SHOP_CURRENCY", "EUR"),\n'
                '        tax_rate=Decimal(os.environ.get("SHOP_TAX_RATE", "0.20")),\n'
                "    )\n",
                "def get_settings() -> Settings:\n"
                "    try:\n"
                '        tax_rate = Decimal(os.environ.get("SHOP_TAX_RATE", "0.20"))\n'
                "    except:\n"
                '        tax_rate = Decimal("0.20")\n'
                "    return Settings(\n"
                '        currency=os.environ.get("SHOP_CURRENCY", "EUR"),\n'
                "        tax_rate=tax_rate,\n"
                "    )\n",
            ),
        ),
    ),
    # --- syntax_error -----------------------------------------------------------
    Scenario(
        id="05-syntax-missing-colon",
        category="syntax_error",
        title="Tidy apply_discount signature",
        root_cause="The `def apply_discount(...)` line in shop/pricing.py is missing its trailing colon.",
        culprit_files=("shop/pricing.py",),
        evidence=("colon",),
        edits=(
            Edit(
                "shop/pricing.py",
                "def apply_discount(price, percent) -> Decimal:\n",
                "def apply_discount(price, percent) -> Decimal\n",
            ),
        ),
    ),
    Scenario(
        id="06-syntax-bad-indent",
        category="syntax_error",
        title="Reformat slugify",
        root_cause="The return statement in slugify (shop/text.py) is over-indented (unexpected indent).",
        culprit_files=("shop/text.py",),
        evidence=("indent",),
        edits=(
            Edit(
                "shop/text.py",
                '    return re.sub(r"[^a-zA-Z0-9]+"',
                '        return re.sub(r"[^a-zA-Z0-9]+"',
            ),
        ),
    ),
    # --- dependency -------------------------------------------------------------
    Scenario(
        id="07-dependency-missing-package",
        category="dependency",
        title="Use unidecode for better slugs",
        root_cause="shop/text.py imports `unidecode`, but the package was never added to requirements.txt.",
        culprit_files=("shop/text.py", "requirements.txt"),
        evidence=("unidecode",),
        edits=(
            Edit("shop/text.py", "import unicodedata\n", "\nfrom unidecode import unidecode\n"),
            Edit(
                "shop/text.py",
                '    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()\n',
                "    ascii_text = unidecode(text)\n",
            ),
        ),
    ),
    Scenario(
        id="08-dependency-nonexistent-version",
        category="dependency",
        title="Add requests for currency rates API",
        root_cause="requirements.txt pins `requests==99.0.0`, a version that does not exist on PyPI.",
        culprit_files=("requirements.txt",),
        evidence=("99.0.0",),
        edits=(
            Edit(
                "requirements.txt",
                "# Runtime dependencies for the shop package (none yet).\n",
                "# Runtime dependencies for the shop package.\nrequests==99.0.0\n",
            ),
        ),
    ),
    Scenario(
        id="09-dependency-version-conflict",
        category="dependency",
        title="Pin HTTP stack for reproducible builds",
        root_cause="requirements.txt pins urllib3==1.20, which conflicts with requests==2.31.0 (needs urllib3>=1.21.1).",
        culprit_files=("requirements.txt",),
        evidence=("urllib3",),
        edits=(
            Edit(
                "requirements.txt",
                "# Runtime dependencies for the shop package (none yet).\n",
                "# Runtime dependencies for the shop package.\nrequests==2.31.0\nurllib3==1.20\n",
            ),
        ),
    ),
    # --- import_error -----------------------------------------------------------
    Scenario(
        id="10-import-renamed-function",
        category="import_error",
        title="Rename add_tax to apply_tax for consistency",
        root_cause="add_tax was renamed to apply_tax in shop/pricing.py, but shop/cart.py and tests still import add_tax.",
        culprit_files=("shop/pricing.py",),
        evidence=("apply_tax",),
        edits=(Edit("shop/pricing.py", "def add_tax(price, rate)", "def apply_tax(price, rate)"),),
    ),
    Scenario(
        id="11-import-circular",
        category="import_error",
        title="Add cart_total_with_tax helper to pricing",
        root_cause="shop/pricing.py now imports shop.cart, which imports shop.pricing: a circular import.",
        culprit_files=("shop/pricing.py",),
        evidence=("circular",),
        edits=(
            Edit(
                "shop/pricing.py",
                "from decimal import ROUND_HALF_UP, Decimal\n",
                "from decimal import ROUND_HALF_UP, Decimal\n\nfrom shop.cart import Cart\n",
            ),
            Edit(
                "shop/pricing.py",
                "    return to_money(Decimal(str(price)) * (Decimal(1) + Decimal(str(rate))))\n",
                "    return to_money(Decimal(str(price)) * (Decimal(1) + Decimal(str(rate))))\n"
                "\n\ndef cart_total_with_tax(cart: Cart, rate) -> Decimal:\n"
                "    return add_tax(cart.subtotal(), rate)\n",
            ),
        ),
    ),
    # --- test_failure -----------------------------------------------------------
    Scenario(
        id="12-test-discount-inverted",
        category="test_failure",
        title="Simplify discount math",
        root_cause="apply_discount now multiplies by percent/100 instead of (100 - percent)/100, returning the discount amount.",
        culprit_files=("shop/pricing.py",),
        evidence=("remaining", "invert", "percent / 100", "percent/100", "discount amount"),
        edits=(
            Edit(
                "shop/pricing.py",
                "    remaining = (Decimal(100) - Decimal(str(percent))) / Decimal(100)\n",
                "    remaining = Decimal(str(percent)) / Decimal(100)\n",
            ),
        ),
    ),
    Scenario(
        id="13-test-rounding-mode",
        category="test_failure",
        title="Round money down to avoid overcharging",
        root_cause="to_money switched from ROUND_HALF_UP to ROUND_DOWN, so 2.675 becomes 2.67 instead of 2.68.",
        culprit_files=("shop/pricing.py",),
        evidence=("ROUND_DOWN",),
        edits=(
            Edit(
                "shop/pricing.py",
                "from decimal import ROUND_HALF_UP, Decimal\n",
                "from decimal import ROUND_DOWN, Decimal\n",
            ),
            Edit("shop/pricing.py", "rounding=ROUND_HALF_UP", "rounding=ROUND_DOWN"),
        ),
    ),
    Scenario(
        id="14-test-subtotal-ignores-quantity",
        category="test_failure",
        title="Speed up subtotal",
        root_cause="Cart.subtotal sums unit_price instead of line_total, so quantities are ignored.",
        culprit_files=("shop/cart.py",),
        evidence=("quantity",),
        edits=(Edit("shop/cart.py", "item.line_total for item", "item.unit_price for item"),),
    ),
    Scenario(
        id="15-test-slug-drops-digits",
        category="test_failure",
        title="Strip symbols from slugs",
        root_cause="The slugify regex changed to [^a-zA-Z]+, which drops digits ('250g' becomes 'g').",
        culprit_files=("shop/text.py",),
        evidence=("digit", "0-9"),
        edits=(Edit("shop/text.py", 'r"[^a-zA-Z0-9]+"', 'r"[^a-zA-Z]+"'),),
    ),
    # --- runtime_error ----------------------------------------------------------
    Scenario(
        id="16-runtime-type-error",
        category="runtime_error",
        title="Avoid double rounding in Cart.add",
        root_cause="Cart.add no longer converts unit_price with to_money, so string prices reach the sum and raise TypeError.",
        culprit_files=("shop/cart.py",),
        evidence=("to_money", "string"),
        edits=(
            Edit(
                "shop/cart.py",
                "LineItem(sku, to_money(unit_price), quantity)",
                "LineItem(sku, unit_price, quantity)",
            ),
        ),
    ),
    Scenario(
        id="17-runtime-attribute-error",
        category="runtime_error",
        title="Rename tax_rate to vat_rate in settings",
        root_cause="Settings.tax_rate was renamed to vat_rate in shop/config.py, but Cart.total still reads settings.tax_rate.",
        culprit_files=("shop/config.py",),
        evidence=("vat_rate",),
        edits=(
            Edit("shop/config.py", "    tax_rate: Decimal\n", "    vat_rate: Decimal\n"),
            Edit("shop/config.py", "        tax_rate=Decimal(", "        vat_rate=Decimal("),
        ),
    ),
    # --- env_config -------------------------------------------------------------
    Scenario(
        id="18-env-required-var-missing",
        category="env_config",
        title="Require explicit tax rate",
        root_cause="get_settings now requires SHOP_TAX_RATE (os.environ[...]) but CI does not set it, raising KeyError.",
        culprit_files=("shop/config.py",),
        evidence=("SHOP_TAX_RATE",),
        edits=(
            Edit(
                "shop/config.py",
                'Decimal(os.environ.get("SHOP_TAX_RATE", "0.20"))',
                'Decimal(os.environ["SHOP_TAX_RATE"])',
            ),
        ),
    ),
    Scenario(
        id="19-env-invalid-default",
        category="env_config",
        title="Make default tax rate more readable",
        root_cause='The default SHOP_TAX_RATE changed to "20%", which Decimal cannot parse (InvalidOperation).',
        culprit_files=("shop/config.py",),
        evidence=("20%",),
        edits=(Edit("shop/config.py", '"SHOP_TAX_RATE", "0.20"', '"SHOP_TAX_RATE", "20%"'),),
    ),
    # --- flaky ------------------------------------------------------------------
    Scenario(
        id="20-flaky-random-input",
        category="flaky",
        title="Add property-style discount test",
        root_cause="The new test picks a random discount; when it picks 0 the price is unchanged and the strict `<` assertion fails.",
        culprit_files=("tests/test_pricing.py",),
        evidence=("random",),
        flaky=True,
        edits=(
            Edit(
                "tests/test_pricing.py", "from decimal import Decimal\n", "import random\nfrom decimal import Decimal\n"
            ),
            Edit(
                "tests/test_pricing.py",
                'def test_add_tax():\n    assert add_tax("10.00", "0.20") == Decimal("12.00")\n',
                'def test_add_tax():\n    assert add_tax("10.00", "0.20") == Decimal("12.00")\n'
                "\n\ndef test_discount_always_lowers_price():\n"
                "    percent = random.choice([0, 10, 25])\n"
                '    assert apply_discount(100, percent) < Decimal("100.00")\n',
            ),
        ),
    ),
    # =========================================================================
    # Held-out scenarios: written before any LLM evaluation and never used to
    # tune the prompt or the baseline rules. Their score is the honest one.
    # =========================================================================
    Scenario(
        id="21-heldout-undefined-name",
        category="lint",
        title="Tidy currency symbol lookup",
        root_cause="format_price references CURRENCY_SYMBOL, but the constant is named CURRENCY_SYMBOLS (ruff F821).",
        culprit_files=("shop/text.py",),
        evidence=("CURRENCY_SYMBOL", "undefined"),
        split="heldout",
        edits=(Edit("shop/text.py", "symbol = CURRENCY_SYMBOLS.get(", "symbol = CURRENCY_SYMBOL.get("),),
    ),
    Scenario(
        id="22-heldout-impossible-version-range",
        category="dependency",
        title="Allow newer requests versions",
        root_cause="requirements.txt asks for requests>=2.31,<2.0, a version range no release can satisfy.",
        culprit_files=("requirements.txt",),
        evidence=("<2.0", "range", "specifier", "satisf"),
        split="heldout",
        edits=(
            Edit(
                "requirements.txt",
                "# Runtime dependencies for the shop package (none yet).\n",
                "# Runtime dependencies for the shop package.\nrequests>=2.31,<2.0\n",
            ),
        ),
    ),
    Scenario(
        id="23-heldout-missing-thousands-separator",
        category="test_failure",
        title="Simplify price formatting",
        root_cause="format_price changed its format spec from ',.2f' to '.2f', dropping the thousands separator.",
        culprit_files=("shop/text.py",),
        evidence=("separator", "comma", ",.2f", "thousands"),
        split="heldout",
        edits=(Edit("shop/text.py", ":,.2f}", ":.2f}"),),
    ),
    Scenario(
        id="24-heldout-dict-lookup-without-fallback",
        category="runtime_error",
        title="Fail loudly on unknown currencies",
        root_cause="format_price now indexes CURRENCY_SYMBOLS[currency] without a fallback, raising KeyError for unknown codes like 'MAD'.",
        culprit_files=("shop/text.py",),
        evidence=("fallback", ".get", "unknown currenc", "CURRENCY_SYMBOLS["),
        split="heldout",
        tags=("misleading",),
        edits=(Edit("shop/text.py", 'CURRENCY_SYMBOLS.get(currency, f"{currency} ")', "CURRENCY_SYMBOLS[currency]"),),
    ),
    Scenario(
        id="25-heldout-renamed-env-var",
        category="env_config",
        title="Use VAT naming for the tax setting",
        root_cause="get_settings now reads SHOP_VAT_RATE instead of SHOP_TAX_RATE, so the configured tax rate is ignored.",
        culprit_files=("shop/config.py",),
        evidence=("SHOP_VAT_RATE",),
        split="heldout",
        tags=("misleading",),
        edits=(
            Edit(
                "shop/config.py", 'os.environ.get("SHOP_TAX_RATE", "0.20")', 'os.environ.get("SHOP_VAT_RATE", "0.20")'
            ),
        ),
    ),
    Scenario(
        id="26-heldout-wrong-module-path",
        category="import_error",
        title="Point cart at the new prices module",
        root_cause="shop/cart.py imports from shop.prices, but the module is shop.pricing.",
        culprit_files=("shop/cart.py",),
        evidence=("shop.prices", "prices"),
        split="heldout",
        edits=(
            Edit(
                "shop/cart.py",
                "from shop.pricing import add_tax, apply_discount, to_money",
                "from shop.prices import add_tax, apply_discount, to_money",
            ),
        ),
    ),
    Scenario(
        id="27-heldout-set-ordering",
        category="flaky",
        title="Test the list of supported currencies",
        root_cause="The new test compares list(set(...)) to a fixed order; set order depends on string hashing, which changes between runs.",
        culprit_files=("tests/test_text.py",),
        evidence=("set", "order", "hash"),
        split="heldout",
        flaky=True,
        edits=(
            Edit(
                "tests/test_text.py",
                '    assert format_price(3, "MAD") == "MAD 3.00"\n',
                '    assert format_price(3, "MAD") == "MAD 3.00"\n'
                "\n\ndef test_supported_currencies():\n"
                '    codes = {"EUR", "USD", "GBP"}\n'
                '    assert list(codes) == ["EUR", "USD", "GBP"]\n',
            ),
        ),
    ),
    Scenario(
        id="28-heldout-unclosed-parenthesis",
        category="syntax_error",
        title="Reformat settings constructor",
        root_cause="A closing parenthesis was removed from the tax_rate line in get_settings, leaving '(' unclosed.",
        culprit_files=("shop/config.py",),
        evidence=("parenthes", "bracket", "never closed", "unclosed"),
        split="heldout",
        edits=(
            Edit(
                "shop/config.py",
                'tax_rate=Decimal(os.environ.get("SHOP_TAX_RATE", "0.20")),',
                'tax_rate=Decimal(os.environ.get("SHOP_TAX_RATE", "0.20"),',
            ),
        ),
    ),
    Scenario(
        id="29-heldout-wrong-test-expectation",
        category="test_failure",
        title="Update tax test",
        root_cause="The code is fine: the PR changed test_add_tax to expect 12.20, but 10.00 plus 20% tax is 12.00.",
        culprit_files=("tests/test_pricing.py",),
        evidence=("12.20", "expectation", "expected value"),
        split="heldout",
        tags=("misleading",),
        edits=(
            Edit(
                "tests/test_pricing.py",
                'assert add_tax("10.00", "0.20") == Decimal("12.00")',
                'assert add_tax("10.00", "0.20") == Decimal("12.20")',
            ),
        ),
    ),
)
