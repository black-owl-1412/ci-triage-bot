"""A no-LLM baseline: keyword rules on the log, first relevant file from the diff.

This is what a reasonable shell script could do. Scoring it next to the LLM
shows how much the model actually adds over pattern matching.
"""

import re

from triage.diagnose import Diagnosis
from triage.logs import failing_step

LINT_CODE = re.compile(r"\b[A-Z]{1,3}\d{3,4}\b")
FILE_LINE = re.compile(r"^([\w./-]+\.py):\d+(?::\d+)?", re.MULTILINE)
MISSING_MODULE = re.compile(r"No module named '([\w.]+)'")
ENV_KEY_ERROR = re.compile(r"KeyError: '[A-Z][A-Z0-9_]+'")
DIFF_FILE = re.compile(r"^diff --git a/(\S+) b/", re.MULTILINE)
LOCAL_PACKAGES = {"shop", "tests"}


def classify(command: str, output: str) -> str:
    if "pip install" in command or "No matching distribution" in output or "ResolutionImpossible" in output:
        return "dependency"
    missing = MISSING_MODULE.search(output)
    if missing and missing.group(1).split(".")[0] not in LOCAL_PACKAGES:
        return "dependency"
    if any(marker in output for marker in ("SyntaxError", "IndentationError", "invalid-syntax")):
        return "syntax_error"
    if "ruff" in command or "flake8" in command:
        return "lint"
    if "ImportError" in output or missing:
        return "import_error"
    if ENV_KEY_ERROR.search(output) or "InvalidOperation" in output:
        return "env_config"
    if re.search(r"^E\s+(TypeError|AttributeError|NameError|ValueError|KeyError|IndexError)", output, re.MULTILINE):
        return "runtime_error"
    return "test_failure"


def culprit(command: str, output: str, diff: str) -> str:
    changed = DIFF_FILE.findall(diff)
    if "ruff" in command:
        located = FILE_LINE.search(output)
        if located:
            return located.group(1)
    # Prefer a changed source file over a changed test file.
    for path in changed:
        if not path.startswith("tests/"):
            return path
    return changed[0] if changed else ""


def diagnose_baseline(log: str, diff: str) -> Diagnosis:
    command, output = failing_step(log)
    category = classify(command, output)
    return Diagnosis(
        category=category,
        culprit_file=culprit(command, output, diff),
        root_cause=f"Keyword rules matched {category}.",
        suggested_fix="(baseline does not suggest fixes)",
        confidence=0.5,
    )
