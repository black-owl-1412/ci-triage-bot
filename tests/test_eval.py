"""Tests for the keyword baseline and the evaluation scoring helpers."""

from bench.baseline import classify, culprit
from bench.eval import explains, normalise_path, summarise
from triage.diagnose import Diagnosis


def diagnosis(root_cause: str, fix: str = "") -> Diagnosis:
    return Diagnosis("lint", "a.py", root_cause, fix or "-", 0.5)


def test_baseline_rules():
    assert classify("python -m pip install -r requirements.txt", "ERROR: No matching distribution") == "dependency"
    assert classify("pytest", "E   ModuleNotFoundError: No module named 'yaml'") == "dependency"
    assert classify("pytest", "E   ModuleNotFoundError: No module named 'shop.prices'") == "import_error"
    assert classify("ruff check .", "a.py:1:1: F401 unused") == "lint"
    assert classify("ruff check .", "invalid-syntax: Expected ':'") == "syntax_error"
    assert classify("pytest", "E   KeyError: 'SHOP_TAX_RATE'") == "env_config"
    assert classify("pytest", "E   TypeError: unsupported operand") == "runtime_error"
    assert classify("pytest", "E   AssertionError: assert 1 == 2") == "test_failure"


def test_baseline_culprit_prefers_source_files_and_lint_locations():
    diff = "diff --git a/tests/test_x.py b/tests/test_x.py\ndiff --git a/shop/x.py b/shop/x.py\n"
    assert culprit("pytest", "", diff) == "shop/x.py"
    assert culprit("ruff check .", "shop/y.py:3:8: F401 unused", diff) == "shop/y.py"
    assert culprit("pytest", "", "") == ""


def test_normalise_path():
    assert normalise_path("./shop/a.py") == "shop/a.py"
    assert normalise_path("`demo_app/shop/a.py`") == "shop/a.py"
    assert normalise_path("b/requirements.txt") == "requirements.txt"


def test_explains_is_case_insensitive_and_checks_the_fix_too():
    assert explains(diagnosis("Rounding switched to round_down"), ["ROUND_DOWN"])
    assert explains(diagnosis("Tests fail", fix="Rename vat_rate back"), ["vat_rate"])
    assert not explains(diagnosis("Something broke"), ["vat_rate"])
    assert not explains(diagnosis("Something broke"), [])


def test_summarise_splits_tuned_and_heldout():
    rows = [
        {"split": "tuned", "category_ok": True, "culprit_ok": True, "explained_ok": False, "seconds": 2.0},
        {"split": "heldout", "category_ok": False, "culprit_ok": True, "explained_ok": True, "seconds": 4.0},
    ]
    summary = summarise(rows)
    assert summary["all"]["both_correct"] == 1
    assert summary["tuned"]["category_correct"] == 1
    assert summary["heldout"] == {
        "scenarios": 1,
        "category_correct": 0,
        "culprit_correct": 1,
        "both_correct": 0,
        "explained": 1,
    }
    assert summary["avg_seconds"] == 3.0
