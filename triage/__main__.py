"""Command line entry point.

python -m triage --log ci.log --diff diff.patch            # PR comment markdown
python -m triage --log ci.log --diff diff.patch --json     # raw diagnosis
"""

import argparse
import json
import sys
from pathlib import Path

from openai import APIError

from triage.diagnose import DiagnosisError, diagnose, render_markdown
from triage.llm import ConfigError, LLMConfig, explain_api_error


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m triage", description="Diagnose a failing CI build.")
    parser.add_argument("--log", type=Path, required=True, help="CI job log of the failed run")
    parser.add_argument("--diff", type=Path, help="diff of the change under test")
    parser.add_argument("--json", action="store_true", help="print the diagnosis as JSON")
    args = parser.parse_args()

    try:
        config = LLMConfig.from_env()
        diff = args.diff.read_text() if args.diff else ""
        result, usage = diagnose(args.log.read_text(), diff, config)
    except APIError as exc:
        print(f"error: {explain_api_error(exc, config)}", file=sys.stderr)
        return 1
    except (ConfigError, DiagnosisError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result.to_dict(), indent=2) if args.json else render_markdown(result))
    print(f"[{config.model}: {usage.prompt_tokens} in / {usage.completion_tokens} out tokens]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
