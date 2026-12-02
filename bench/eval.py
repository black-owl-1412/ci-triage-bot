"""Score the triage bot against the broken-build fixtures.

For each fixture the bot sees only ci.log and diff.patch. Its answer is then
compared with expected.json:

    category  the failure category matches
    culprit   the culprit file is one of the files that need fixing
    explained the root cause or fix names the actual change (a key term from
              the scenario, e.g. `vat_rate` or `ROUND_DOWN`). A rough proxy
              for explanation quality, which keyword rules cannot provide.

Scenarios are split into "tuned" (used while writing the prompt) and "heldout"
(added after the prompt was frozen). Held-out accuracy is the honest number.

Usage:
    python -m bench.eval                # LLM from .env / defaults (local Ollama)
    python -m bench.eval --baseline     # keyword rules, no LLM
    python -m bench.eval --only 11 17   # fixtures whose id starts with 11 or 17

Results are saved to results/<model>.json after every scenario; --only updates
those scenarios in the saved file and keeps the rest.
"""

import argparse
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

from openai import APIError

from bench.baseline import diagnose_baseline
from bench.run import FIXTURES, ROOT
from triage.diagnose import Diagnosis, DiagnosisError, Usage, diagnose
from triage.llm import ConfigError, LLMConfig, explain_api_error

RESULTS = ROOT / "results"
SPLITS = ("tuned", "heldout")

Diagnoser = Callable[[str, str], tuple[Diagnosis, Usage]]


def normalise_path(path: str) -> str:
    path = path.strip().strip("`'\"").removeprefix("./")
    for prefix in ("demo_app/", "a/", "b/"):
        path = path.removeprefix(prefix)
    return path


def explains(diagnosis: Diagnosis, evidence: list[str]) -> bool:
    text = f"{diagnosis.root_cause} {diagnosis.suggested_fix}".lower()
    return any(term.lower() in text for term in evidence)


def evaluate(fixture: Path, run: Diagnoser) -> dict:
    expected = json.loads((fixture / "expected.json").read_text())
    row = {
        "id": fixture.name,
        "split": expected.get("split", "tuned"),
        "expected_category": expected["category"],
        "expected_culprits": expected["culprit_files"],
    }
    started = time.monotonic()
    try:
        diagnosis, usage = run((fixture / "ci.log").read_text(), (fixture / "diff.patch").read_text())
    except DiagnosisError as exc:
        return row | {"error": str(exc), "category_ok": False, "culprit_ok": False, "explained_ok": False}
    return row | {
        "diagnosis": diagnosis.to_dict(),
        "category_ok": diagnosis.category == expected["category"],
        "culprit_ok": normalise_path(diagnosis.culprit_file) in expected["culprit_files"],
        "explained_ok": explains(diagnosis, expected.get("evidence", [])),
        "tokens": usage.prompt_tokens + usage.completion_tokens,
        "seconds": round(time.monotonic() - started, 1),
    }


def summarise(rows: list[dict]) -> dict:
    def score(subset: list[dict]) -> dict:
        n = len(subset)
        if not n:
            return {"scenarios": 0}
        return {
            "scenarios": n,
            "category_correct": sum(r["category_ok"] for r in subset),
            "culprit_correct": sum(r["culprit_ok"] for r in subset),
            "both_correct": sum(r["category_ok"] and r["culprit_ok"] for r in subset),
            "explained": sum(r["explained_ok"] for r in subset),
        }

    timed = [r["seconds"] for r in rows if r.get("seconds")]
    return {
        "all": score(rows),
        **{split: score([r for r in rows if r["split"] == split]) for split in SPLITS},
        "avg_seconds": round(sum(timed) / len(timed), 1) if timed else 0,
        "total_tokens": sum(r.get("tokens", 0) for r in rows),
    }


def merge(previous: list[dict], new: list[dict]) -> list[dict]:
    by_id = {row["id"]: row for row in previous} | {row["id"]: row for row in new}
    return [by_id[key] for key in sorted(by_id)]


def save(out: Path, name: str, rows: list[dict]) -> dict:
    summary = {"model": name, **summarise(rows)}
    out.write_text(json.dumps({"summary": summary, "results": rows}, indent=2, ensure_ascii=False) + "\n")
    return summary


def describe(name: str, s: dict) -> str:
    n = s["scenarios"]
    if not n:
        return f"{name:<8} (none)"
    return (
        f"{name:<8} category {s['category_correct']}/{n} · culprit {s['culprit_correct']}/{n}"
        f" · both {s['both_correct']}/{n} · explained {s['explained']}/{n}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", help="fixture id prefixes to evaluate")
    parser.add_argument("--baseline", action="store_true", help="score the keyword-rules baseline instead of an LLM")
    args = parser.parse_args()

    if args.baseline:
        name, config = "regex-baseline", None

        def run(log: str, diff: str) -> tuple[Diagnosis, Usage]:
            return diagnose_baseline(log, diff), Usage()
    else:
        try:
            config = LLMConfig.from_env()
        except ConfigError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        name, client = config.model, config.client()

        def run(log: str, diff: str) -> tuple[Diagnosis, Usage]:
            return diagnose(log, diff, config, client)

    fixtures = sorted(p for p in FIXTURES.iterdir() if (p / "expected.json").is_file())
    if args.only:
        fixtures = [p for p in fixtures if any(p.name.startswith(prefix) for prefix in args.only)]

    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / f"{name.replace('/', '__').replace(':', '_')}.json"
    # --only re-scores some scenarios and keeps the others from the last saved run.
    previous = json.loads(out.read_text())["results"] if args.only and out.exists() else []
    print(f"Evaluating {name} on {len(fixtures)} scenarios\n", flush=True)
    rows = []
    for fixture in fixtures:
        try:
            row = evaluate(fixture, run)
        except APIError as exc:
            print(f"\nerror: {explain_api_error(exc, config)}", file=sys.stderr)
            return 1
        rows.append(row)
        save(out, name, merge(previous, rows))
        got = row.get("diagnosis", {})
        mark = "✓" if row["category_ok"] else "✗"
        mark_file = "✓" if row["culprit_ok"] else "✗"
        mark_why = "✓" if row["explained_ok"] else "✗"
        print(
            f"{row['id']:<36} {mark} {got.get('category', 'ERROR'):<14}"
            f" {mark_file} {got.get('culprit_file', row.get('error', ''))[:30]:<30}"
            f" {mark_why} why {row.get('seconds', 0):>6}s",
            flush=True,
        )

    rows = merge(previous, rows)
    summary = save(out, name, rows)
    print()
    for key in ("all", *SPLITS):
        print(describe(key, summary[key]))
    print(f"avg {summary['avg_seconds']}s per diagnosis · {summary['total_tokens']:,} tokens")

    print(f"saved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
