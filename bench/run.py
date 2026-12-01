"""Generate CI logs and diffs for every broken-build scenario.

For each scenario this copies demo_app/ into a temp dir, applies the edits,
runs the same steps as a GitHub Actions job (install, lint, test) and writes:

    fixtures/<scenario-id>/ci.log         what the triage bot will read
    fixtures/<scenario-id>/diff.patch     the commit that broke the build
    fixtures/<scenario-id>/expected.json  ground truth, used only for scoring

Usage:
    python -m bench.run                 # all scenarios
    python -m bench.run --only 05 12    # scenarios whose id starts with 05 or 12
    python -m bench.run --baseline      # check the unmodified app passes
"""

import argparse
import difflib
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path

from bench.scenarios import SCENARIOS, Scenario

ROOT = Path(__file__).resolve().parent.parent
DEMO_APP = ROOT / "demo_app"
FIXTURES = ROOT / "fixtures"

# Paths are rewritten so logs look like a GitHub runner and never contain local paths.
RUNNER_WORKDIR = "/home/runner/work/shop/shop"
RUNNER_PYTHON = "/opt/hostedtoolcache/Python/3.12.7/x64"

CI_STEPS = (
    (
        "Install dependencies",
        [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"],
    ),
    ("Lint", [sys.executable, "-m", "ruff", "check", "--no-cache", "--output-format=full", "."]),
    ("Test", [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--color=no"]),
)
FLAKY_MAX_RUNS = 30


class ScenarioError(Exception):
    pass


def apply_edits(workdir: Path, scenario: Scenario) -> dict[str, tuple[str, str]]:
    """Apply a scenario's edits in place. Returns {path: (before, after)} for the diff."""
    changed: dict[str, tuple[str, str]] = {}
    for edit in scenario.edits:
        path = workdir / edit.file
        before = path.read_text()
        count = before.count(edit.find)
        if count != 1:
            raise ScenarioError(
                f"{scenario.id}: expected the text to replace exactly once in {edit.file}, found {count}: {edit.find!r}"
            )
        after = before.replace(edit.find, edit.replace)
        path.write_text(after)
        original = changed.get(edit.file, (before, ""))[0]
        changed[edit.file] = (original, after)
    return changed


def unified_diff(changed: dict[str, tuple[str, str]]) -> str:
    parts = []
    for file, (before, after) in sorted(changed.items()):
        parts.append(f"diff --git a/{file} b/{file}\n")
        parts.extend(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=f"a/{file}",
                tofile=f"b/{file}",
            )
        )
    return "".join(parts)


def scrub(text: str, workdir: Path) -> str:
    replacements = {
        str(workdir): RUNNER_WORKDIR,
        sys.prefix: RUNNER_PYTHON,
        f"{sys.base_prefix}/lib/": f"{RUNNER_PYTHON}/lib/",
        str(Path.home()): "/home/runner",
    }
    for old, new in sorted(replacements.items(), key=lambda kv: -len(kv[0])):
        text = text.replace(old, new)
    return text


def run_ci(workdir: Path) -> tuple[int, str]:
    """Run CI steps in order, stopping at the first failure, like a GitHub job."""
    # A minimal, runner-like environment: tracebacks that print os.environ must not
    # leak anything from the machine that generated the fixtures.
    env = {
        "PATH": f"{Path(sys.executable).parent}:/usr/local/bin:/usr/bin:/bin",
        "HOME": "/home/runner",  # fake, so truncated tracebacks can't reveal the real one
        "PIP_NO_CACHE_DIR": "1",
        "LANG": "C.UTF-8",
        "CI": "true",
        "GITHUB_ACTIONS": "true",
        "PYTHONDONTWRITEBYTECODE": "1",
        "NO_COLOR": "1",
    }
    log = []
    for _step_name, cmd in CI_STEPS:
        shown = " ".join(["python", *cmd[1:]])
        log.append(f"##[group]Run {shown}\n{shown}\n##[endgroup]\n")
        proc = subprocess.run(cmd, cwd=workdir, env=env, capture_output=True, text=True, timeout=300)
        log.append(proc.stdout + proc.stderr)
        if proc.returncode != 0:
            log.append(f"##[error]Process completed with exit code {proc.returncode}.\n")
            return proc.returncode, scrub("".join(log), workdir)
    return 0, scrub("".join(log), workdir)


def run_scenario(scenario: Scenario | None) -> tuple[int, str, str]:
    with tempfile.TemporaryDirectory(prefix="ci-triage-") as tmp:
        workdir = Path(tmp) / "shop"
        shutil.copytree(DEMO_APP, workdir, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        diff = unified_diff(apply_edits(workdir, scenario)) if scenario else ""
        runs = FLAKY_MAX_RUNS if scenario and scenario.flaky else 1
        for _ in range(runs):
            code, log = run_ci(workdir)
            if code != 0:
                break
        return code, log, diff


def write_fixture(scenario: Scenario, log: str, diff: str) -> None:
    out = FIXTURES / scenario.id
    out.mkdir(parents=True, exist_ok=True)
    (out / "ci.log").write_text(log)
    (out / "diff.patch").write_text(diff)
    write_labels(scenario)


def write_labels(scenario: Scenario) -> None:
    expected = {k: v for k, v in asdict(scenario).items() if k != "edits"}
    (FIXTURES / scenario.id / "expected.json").write_text(json.dumps(expected, indent=2) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", help="scenario id prefixes to run")
    parser.add_argument("--baseline", action="store_true", help="check the unmodified demo app passes CI")
    parser.add_argument("--labels-only", action="store_true", help="rewrite expected.json files without running CI")
    args = parser.parse_args()

    if args.baseline:
        code, log, _ = run_scenario(None)
        print(log if code else "baseline: CI passes")
        return code

    selected = [s for s in SCENARIOS if not args.only or any(s.id.startswith(p) for p in args.only)]
    if args.labels_only:
        for scenario in selected:
            write_labels(scenario)
        print(f"rewrote labels for {len(selected)} scenarios")
        return 0

    problems = 0
    for scenario in selected:
        code, log, diff = run_scenario(scenario)
        if code == 0:
            print(f"FAIL  {scenario.id}: CI passed, but this scenario should break it")
            problems += 1
            continue
        write_fixture(scenario, log, diff)
        last_error = next((line for line in reversed(log.splitlines()) if line and not line.startswith("##[")), "")
        print(f"ok    {scenario.id:<36} {last_error[:70]}")
    print(f"\n{len(selected) - problems}/{len(selected)} scenarios produced a failing build")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
