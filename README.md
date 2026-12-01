# CI Triage Bot

An LLM agent that reads a failing CI build, works out **why** it failed, and explains the root cause on the pull request: the failure category, the file to fix, and a suggested fix.

It's measured against a benchmark of 20 deliberately broken commits, so its accuracy is a number, not a claim.

> **Status:** stages 1–2 are done (benchmark and triage engine). Evaluation results and the GitHub Action are next.

## How it works

```
CI job fails ──► GitHub Action collects the failed log + PR diff
                         │
                         ▼
               Triage engine (one LLM call)
               - classify the failure (8 categories)
               - locate the culprit file
               - explain the root cause, suggest a fix
                         │
                         ▼
              Comment on the pull request
```

## The benchmark

`demo_app/` is a small, fully tested shop pricing library (cart, discounts, tax, slugs). `bench/scenarios.py` breaks it in 20 realistic ways, each with ground-truth labels:

| Category | Scenarios | Example |
|---|---|---|
| `lint` | 4 | unused import, bare `except:` |
| `syntax_error` | 2 | missing colon, bad indent |
| `dependency` | 3 | non-existent version pin, `requests`/`urllib3` conflict |
| `import_error` | 2 | renamed function, circular import |
| `test_failure` | 4 | inverted discount math, wrong rounding mode |
| `runtime_error` | 2 | `TypeError` from unconverted input, renamed attribute |
| `env_config` | 2 | required env var missing, unparseable default |
| `flaky` | 1 | test depends on a random value |

Several cases are deliberately misleading. For example, in `17-runtime-attribute-error` the traceback points at `cart.py`, but the real cause is a rename in `config.py` that only shows up in the diff.

`bench/run.py` applies each scenario to a temp copy of the app, runs the same steps as the GitHub Actions job (install, lint, test), and records what the bot will see:

```
fixtures/<scenario>/ci.log         # the failing job log (paths rewritten to look like a GitHub runner)
fixtures/<scenario>/diff.patch     # the commit that broke the build
fixtures/<scenario>/expected.json  # ground truth, used only for scoring
```

## The triage engine

`triage/` turns a failed log and a diff into a structured diagnosis:

1. **Find the failing step** (`triage/logs.py`): keep only the last GitHub Actions step, strip timestamps and colours, and trim long output to its start and end, where commands, tracebacks, and summaries live.
2. **Ask the LLM** (`triage/diagnose.py`): one call with the 8 categories, the trimmed log, and the diff. The model must reply with JSON: `category`, `culprit_file`, `root_cause`, `suggested_fix`, `confidence`.
3. **Validate**: an unknown category, missing fields, or invalid JSON triggers one retry that tells the model what was wrong.
4. **Render** as a pull request comment.

Design choices:

- **Free and local.** It defaults to Llama (`llama3.2:3b`) running on your machine through [Ollama](https://ollama.com), with no API key and no data leaving the machine. Any OpenAI-compatible API (Groq, Gemini, OpenRouter) works by changing `.env`. Prompts are capped at about 2.5K tokens, so they fit Ollama's default 4K context window and run reasonably fast on a CPU.
- **Untrusted input.** CI logs and diffs come from pull requests, so the prompt tells the model to treat them as data and ignore any instructions inside them.
- **Testable without a key.** Unit tests use a fake LLM client, and a test checks that the ground-truth labels never reach the prompt.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# Local LLM (once): install Ollama from https://ollama.com, then
ollama pull llama3.2:3b

pytest                            # unit tests, no key or network needed
python -m bench.run --baseline    # the unmodified demo app passes CI
python -m bench.run               # regenerate all 20 failing-build fixtures (needs PyPI access)

# Diagnose one failure
python -m triage --log fixtures/17-runtime-attribute-error/ci.log \
                 --diff fixtures/17-runtime-attribute-error/diff.patch

# Score the bot on all 20 scenarios
python -m bench.eval
```

## Roadmap

- [x] **Stage 1: benchmark.** Demo app, 20 broken-build scenarios, and the fixture generator.
- [x] **Stage 2: triage engine.** Log trimming, LLM diagnosis with validated JSON output, and a local Llama model by default (any OpenAI-compatible API optional).
- [ ] **Stage 3: evaluation.** Score category accuracy and culprit-file accuracy on all 20 scenarios, and compare against a regex-only baseline.
- [ ] **Stage 4: GitHub Action.** Run on real failing PRs and post the diagnosis as a comment. Stretch goal: propose a fix and open a PR only if the tests pass.

## Project layout

```
triage/          the bot: log trimming, LLM diagnosis, PR comment rendering
demo_app/        target app: shop/ package + tests (the thing that gets broken)
bench/           scenario catalog, fixture generator, evaluation
fixtures/        generated logs, diffs, and labels (committed, so evals run offline)
tests/           unit tests (fake LLM, no network)
results/         saved evaluation runs, one file per model
```
