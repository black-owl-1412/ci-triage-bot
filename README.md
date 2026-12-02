# CI Triage Bot

A GitHub Action that reads a failing CI build, works out **why** it failed, and comments on the pull request with the failure type, the file to fix, the root cause and a suggested fix.

It runs **Llama locally through [Ollama](https://ollama.com)**, on your machine or directly on the GitHub runner, so it needs **no API key, no secrets, and no paid service**, and logs never leave the runner. It is scored on a benchmark of 29 deliberately broken commits, 9 of them held out, so its accuracy is a measured number rather than a claim.

**Live example:** [PR #1](https://github.com/black-owl-1412/ci-triage-bot/pull/1) renames a settings field. The traceback points at `cart.py`, but the bot traces it back to the change in `config.py`:

> ### 🔍 CI triage
> **Category:** Import error · **Culprit:** `shop/config.py` · **Confidence:** 100%
>
> **Root cause:** The 'tax_rate' attribute was renamed to 'vat_rate' in the Settings class, but the code still tries to access 'tax_rate'.
>
> **Suggested fix:** Change 'tax_rate' to 'vat_rate' in the get_settings() function calls.

The culprit and the root cause are right. The category is wrong (it should be *Runtime error*); see the [results](#results) for how often that happens.

## How it works

```
 PR pushed ──► "Demo app tests" job fails
                     │
                     ▼
 "CI triage bot" job (same runner, no secrets)
   1. install Ollama + cached Llama model
   2. fetch the failed job's log (GitHub API) and the PR diff
   3. triage/logs.py   keep only the failed step, strip noise, trim to fit
   4. triage/rules.py  facts that follow from the step itself
                       (install step → dependency, linter → lint/syntax)
   5. triage/diagnose.py  one Llama call → JSON, validated, retried once
                     │
                     ▼
 comment on the PR (edited in place on re-runs)
```

Design choices:

- **Rules where rules are certain, the LLM where judgment is needed.** Which step failed determines some categories by definition, so code decides those. The model handles the hard part: test-step failures, the culprit file, and explaining the change. This raised the 3B model's tuned category score from 14/20 to 16/20 compared with a prompt-only version.
- **Built for small models.** Prompts are capped at about 2.5K tokens, so they fit Ollama's default 4K context and run on a CPU. Replies are capped at 512 tokens, because small models in JSON mode sometimes loop forever, and a cut-off or aborted reply triggers one retry.
- **Untrusted input.** Logs and diffs come from pull requests, so the prompt tells the model to treat them as data and ignore instructions inside them. The workflow has only `pull-requests: write` and `actions: read` permissions.
- **Provider-agnostic.** Any OpenAI-compatible endpoint works through `.env` (see `.env.example`), but the default and everything below are 100% local.

## Results

Each scenario is scored on three things:
- **Category:** the right failure type out of 8.
- **Culprit:** the right file to fix.
- **Explained:** the root cause or fix names the actual change, e.g. `vat_rate` or `ROUND_DOWN`. This is a rough keyword check.

The **tuned** set (20) was used while building the prompt and the rules. The **held-out** set (9) was written before any model was evaluated and never used for tuning, so it is the honest number.

| Approach | Tuned: category | Tuned: culprit | Tuned: explained | **Held-out: category** | **Held-out: culprit** | **Held-out: explained** | Time / diagnosis (CPU) |
|---|---|---|---|---|---|---|---|
| Keyword rules (no LLM) | 19/20 | 20/20 | 0/20 | **6/9** | **9/9** | **0/9** | instant |
| Llama 3.2 3B | 16/20 | 19/20 | 17/20 | **4/9** | **7/9** | **5/9** | 25 s |
| Llama 3.1 8B | 17/20 | 19/20 | 16/20 | **7/9** | **8/9** | **9/9** | 89 s |

Raw outputs for every scenario are in [`results/`](results/). Reproduce them with `python -m bench.eval`.

### What the numbers say

- **Keyword rules win at classification, but they can't explain anything.** Rules written by someone who knows the scenarios score 19/20, then drop to 6/9 on held-out cases. For example, `KeyError: 'MAD'` looks like a missing environment variable but is a code bug. That drop is exactly why the held-out set exists.
- **The LLM's value is the explanation.** Rules never say *what* changed. The 3B model names the exact change in 17/20 tuned cases, and pinpoints the culprit even when the traceback points somewhere else.
- **The 3B model's weak spot is the category.** It over-uses "import error" for anything with an exception.
- **8B is the only approach that beats the rules on held-out categories** (7/9 vs 6/9). It also explains all 9 held-out cases and never looped, but it is about 3.5× slower on a CPU (89 s vs 25 s per diagnosis). The default stays 3B for speed; set `LLM_MODEL=llama3.1:8b` for accuracy.
- **No model recognised a flaky test.** Both labelled the random-input and set-ordering failures as ordinary test failures. A single log can't show nondeterminism, so this likely needs a re-run signal rather than a better prompt.
- **More prompt isn't always better.** A longer prompt with an 8-step decision list and "quote the error line first" scored *worse* (14/20 category, 17/20 culprit) than the simple prompt plus code rules. It was discarded.
- **Reliability matters as much as accuracy.** Two of the 3B model's held-out failures happened because it looped until Ollama aborted it, twice in a row. The bot reports that as an error instead of posting a wrong comment.

### Limitations

- The benchmark is one small Python project. 29 scenarios with 9 held out is enough to compare approaches, but not enough for precise accuracy figures.
- "Explained" is a keyword check, not a human judgement of explanation quality.
- On a CPU, a diagnosis takes 10–80 seconds with 3B and 40–240 seconds with 8B. On GitHub's free runners, the whole triage job (install Ollama, load the model, diagnose, comment) took 84 seconds with the model cached and 222 seconds on the first run.

## The benchmark

`demo_app/` is a small, fully tested shop pricing library (cart, discounts, tax, slugs). `bench/scenarios.py` breaks it in 29 realistic ways across 8 categories:

| Category | Tuned | Held-out | Examples |
|---|---|---|---|
| `lint` | 4 | 1 | unused import, bare `except:`, undefined name |
| `syntax_error` | 2 | 1 | missing colon, bad indent, unclosed parenthesis |
| `dependency` | 3 | 1 | missing package, non-existent pin, impossible version range |
| `import_error` | 2 | 1 | renamed function, circular import, wrong module path |
| `test_failure` | 4 | 2 | inverted discount math, wrong rounding, **wrong test expectation** |
| `runtime_error` | 2 | 1 | `TypeError` from unconverted input, renamed attribute |
| `env_config` | 2 | 1 | required env var missing, **renamed env var silently ignored** |
| `flaky` | 1 | 1 | random input, set ordering |

`bench/run.py` applies each scenario to a temp copy of the app and runs the same steps as the GitHub Actions job (install, lint, test) in a minimal runner-like environment. It records exactly what the bot will see:

```
fixtures/<scenario>/ci.log         # the failing job log
fixtures/<scenario>/diff.patch     # the commit that broke the build
fixtures/<scenario>/expected.json  # ground truth, used only for scoring
```

A unit test checks that the ground truth never reaches the prompt.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# Local LLM (once): install Ollama from https://ollama.com, then
ollama pull llama3.2:3b

pytest                            # unit tests (fake LLM, no network)
python -m bench.run --baseline    # the unmodified demo app passes CI
python -m bench.run               # regenerate the failing-build fixtures (needs PyPI access)

# Diagnose one failure
python -m triage --log fixtures/17-runtime-attribute-error/ci.log \
                 --diff fixtures/17-runtime-attribute-error/diff.patch

# Score it
python -m bench.eval              # LLM (local Llama by default)
python -m bench.eval --baseline   # keyword rules
LLM_MODEL=llama3.1:8b python -m bench.eval
```

## Using it in another repository

See [`.github/workflows/demo-ci.yml`](.github/workflows/demo-ci.yml). Add a `triage` job that `needs:` your test job, runs `if: failure()`, and has `pull-requests: write` and `actions: read` permissions. It fetches the failed job's log and the PR diff with `gh`, runs `python -m triage`, and posts the result with `gh pr comment --edit-last --create-if-none`.

## Project layout

```
triage/          the bot: log parsing, step rules, LLM diagnosis, PR comment
bench/           scenario catalog, fixture generator, keyword baseline, evaluation
demo_app/        target app: shop/ package + tests (the thing that gets broken)
fixtures/        generated logs, diffs and labels (committed, so evals run offline)
results/         evaluation output, one file per model
tests/           unit tests
.github/         repo CI + the demo CI with the triage bot
```
