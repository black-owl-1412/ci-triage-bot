"""Facts that follow from which CI step failed, so the LLM doesn't have to guess them.

These are definitions, not heuristics: if the install step fails, it's a dependency
problem; if the linter fails, it's lint (or a syntax error if it couldn't parse the
file). Small models misclassify these surprisingly often, so code decides them and
the model explains the cause. Test-step failures are left entirely to the model.
"""

import re

INSTALL_STEP = re.compile(r"\b(pip3?|uv|poetry|pipenv|npm|yarn|pnpm)\b.*\b(install|add|sync)\b")
LINT_STEP = re.compile(r"\b(ruff|flake8|pylint|eslint)\b")
SYNTAX_MARKERS = ("SyntaxError", "IndentationError", "invalid-syntax", "E999")


def step_category(command: str, output: str) -> tuple[str, str] | None:
    """Return (category, reason) when the failed step alone determines the category."""
    if INSTALL_STEP.search(command):
        return "dependency", "The failed step installs dependencies."
    if LINT_STEP.search(command) and not re.search(r"\bpytest\b", command):
        if any(marker in output for marker in SYNTAX_MARKERS):
            return "syntax_error", "The failed step is the linter, and it could not parse a file."
        return "lint", "The failed step is the linter, and it reported rule violations."
    return None
