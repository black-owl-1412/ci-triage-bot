"""Failure categories the triage bot can assign."""

CATEGORIES = {
    "lint": "Linter rejected the code (unused names, style rules).",
    "syntax_error": "Python could not parse a file.",
    "import_error": "An internal import is broken (renamed symbol, circular import).",
    "dependency": "A third-party package is missing, unpinnable, or conflicting.",
    "test_failure": "Code runs but returns the wrong result, so an assertion fails.",
    "runtime_error": "Code raises an unexpected exception (TypeError, AttributeError...).",
    "env_config": "Configuration or environment variables are missing or invalid.",
    "flaky": "The test is nondeterministic and fails only some of the time.",
}
