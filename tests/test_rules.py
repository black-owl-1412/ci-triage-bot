import json

from tests.test_triage import CONFIG, GOOD_REPLY, FakeClient, fixture
from triage.diagnose import build_messages, diagnose
from triage.rules import step_category


def test_install_step_is_a_dependency_problem():
    assert step_category("python -m pip install -r requirements.txt", "ERROR: ...")[0] == "dependency"
    assert step_category("npm install", "")[0] == "dependency"


def test_linter_step_is_lint_unless_it_cannot_parse():
    assert step_category("ruff check .", "a.py:1:8: F401 unused")[0] == "lint"
    assert step_category("python -m ruff check --output-format=full .", "invalid-syntax: Expected ':'")[0] == (
        "syntax_error"
    )


def test_test_step_is_left_to_the_model():
    assert step_category("python -m pytest", "E   AssertionError") is None
    assert step_category("pytest --ruff", "") is None
    assert step_category("", "anything") is None


def test_known_facts_are_in_the_prompt_and_override_the_model():
    log, diff = fixture("01-lint-unused-import")
    assert 'The category is "lint"' in build_messages(log, diff)[1]["content"]
    client = FakeClient(json.dumps(GOOD_REPLY | {"category": "import_error"}))
    diagnosis, _ = diagnose(log, diff, CONFIG, client)
    assert diagnosis.category == "lint"


def test_no_known_facts_for_test_failures():
    log, diff = fixture("17-runtime-attribute-error")
    assert "Known facts" not in build_messages(log, diff)[1]["content"]
