"""Tests for the triage package. A fake LLM client is used, so no key or network is needed."""

import json
from types import SimpleNamespace

import pytest

from bench.run import FIXTURES
from bench.scenarios import SCENARIOS
from triage.diagnose import DiagnosisError, build_messages, diagnose, parse_diagnosis, render_markdown
from triage.llm import ConfigError, LLMConfig
from triage.logs import failing_step, trim

CONFIG = LLMConfig(model="fake-model")
GOOD_REPLY = {
    "category": "runtime_error",
    "culprit_file": "shop/config.py",
    "root_cause": "tax_rate was renamed to vat_rate but cart.py still reads tax_rate.",
    "suggested_fix": "Rename the field back or update Cart.total.",
    "confidence": 0.9,
}


class FakeClient:
    """Mimics client.chat.completions.create and returns queued replies in order."""

    def __init__(self, *replies: str):
        self.replies = list(replies)
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        reply = self.replies.pop(0)
        content, finish_reason = reply if isinstance(reply, tuple) else (reply, "stop")
        message = SimpleNamespace(content=content)
        usage = SimpleNamespace(prompt_tokens=100, completion_tokens=20)
        choice = SimpleNamespace(message=message, finish_reason=finish_reason)
        return SimpleNamespace(choices=[choice], usage=usage)


def fixture(scenario_id: str) -> tuple[str, str]:
    folder = FIXTURES / scenario_id
    return (folder / "ci.log").read_text(), (folder / "diff.patch").read_text()


# --- log handling -----------------------------------------------------------------


def test_failing_step_returns_only_the_last_step():
    log, _ = fixture("17-runtime-attribute-error")
    command, output = failing_step(log)
    assert command.startswith("python -m pytest")
    assert "AttributeError" in output
    assert "ruff" not in output and "##[" not in output


def test_failing_step_strips_github_timestamps():
    log = (
        "2026-12-01T10:00:00.1234567Z ##[group]Run pytest\n"
        "2026-12-01T10:00:00.2234567Z pytest\n"
        "2026-12-01T10:00:01.0000000Z ##[endgroup]\n"
        "2026-12-01T10:00:02.0000000Z E   AssertionError\n"
    )
    assert failing_step(log) == ("pytest", "E   AssertionError")


GITHUB_JOB_LOG = """\
2026-12-01T10:00:00.0000000Z ##[group]Run actions/checkout@v4
2026-12-01T10:00:00.1000000Z with:
2026-12-01T10:00:00.2000000Z ##[endgroup]
2026-12-01T10:00:01.0000000Z Syncing repository: me/shop
2026-12-01T10:00:02.0000000Z ##[group]Run ruff check .
2026-12-01T10:00:02.1000000Z ruff check .
2026-12-01T10:00:02.2000000Z shell: /usr/bin/bash -e {0}
2026-12-01T10:00:02.3000000Z env:
2026-12-01T10:00:02.4000000Z   pythonLocation: /opt/hostedtoolcache/Python/3.12.7/x64
2026-12-01T10:00:02.5000000Z ##[endgroup]
2026-12-01T10:00:03.0000000Z shop/pricing.py:3:8: F401 [*] `json` imported but unused
2026-12-01T10:00:03.1000000Z ##[error]shop/pricing.py:3:8: F401 `json` imported but unused
2026-12-01T10:00:03.2000000Z ##[error]Process completed with exit code 1.
2026-12-01T10:00:04.0000000Z Post job cleanup.
2026-12-01T10:00:04.1000000Z ##[group]Run actions/cache/save
2026-12-01T10:00:04.2000000Z Cache saved successfully
2026-12-01T10:00:04.3000000Z ##[endgroup]
2026-12-01T10:00:05.0000000Z Cleaning up orphan processes
"""


def test_failing_step_handles_a_real_github_job_log():
    command, output = failing_step(GITHUB_JOB_LOG)
    assert command == "ruff check ."
    assert output == (
        "shop/pricing.py:3:8: F401 [*] `json` imported but unused\n"
        "error: shop/pricing.py:3:8: F401 `json` imported but unused"
    )


def test_failing_step_without_markers_returns_whole_log():
    assert failing_step("just some output\nError: boom") == ("", "just some output\nError: boom")


def test_trim_keeps_start_and_end():
    text = "\n".join(f"line {i}" for i in range(1000))
    trimmed = trim(text, 500)
    assert len(trimmed) < 600
    assert trimmed.startswith("line 0") and trimmed.endswith("line 999")
    assert "lines omitted" in trimmed


def test_trim_leaves_short_text_alone():
    assert trim("short", 100) == "short"


# --- prompt -----------------------------------------------------------------------


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.id)
def test_prompt_never_leaks_ground_truth(scenario):
    log, diff = fixture(scenario.id)
    prompt = json.dumps(build_messages(log, diff))
    assert scenario.root_cause not in prompt
    assert "expected.json" not in prompt


def test_prompt_fits_local_context_window():
    # ~4 characters per token. Ollama's default context is 4,096 tokens, and the answer needs room too.
    longest = max(len(json.dumps(build_messages(*fixture(s.id)))) for s in SCENARIOS)
    assert longest / 4 < 3_000


# --- parsing ----------------------------------------------------------------------


def test_parse_accepts_json_wrapped_in_a_code_fence():
    reply = "```json\n" + json.dumps(GOOD_REPLY) + "\n```"
    assert parse_diagnosis(reply).culprit_file == "shop/config.py"


def test_parse_normalises_fields():
    diagnosis = parse_diagnosis(
        json.dumps(GOOD_REPLY | {"category": "Lint", "culprit_file": "./a.py", "confidence": 7})
    )
    assert (diagnosis.category, diagnosis.culprit_file, diagnosis.confidence) == ("lint", "a.py", 1.0)


@pytest.mark.parametrize(
    "reply",
    [
        "no json here",
        "{not json}",
        json.dumps(GOOD_REPLY | {"category": "cosmic_rays"}),
        json.dumps({"category": "lint"}),
    ],
)
def test_parse_rejects_bad_replies(reply):
    with pytest.raises(DiagnosisError):
        parse_diagnosis(reply)


# --- diagnose ---------------------------------------------------------------------


def test_diagnose_returns_parsed_result_and_usage():
    client = FakeClient(json.dumps(GOOD_REPLY))
    diagnosis, usage = diagnose(*fixture("17-runtime-attribute-error"), CONFIG, client)
    assert diagnosis.category == "runtime_error"
    assert (usage.calls, usage.prompt_tokens) == (1, 100)
    call = client.calls[0]
    assert call["model"] == "fake-model"
    assert call["response_format"] == {"type": "json_object"}
    assert "reasoning_effort" not in call  # Llama doesn't take it


def test_diagnose_retries_once_after_invalid_reply():
    client = FakeClient("I think it's a lint error", json.dumps(GOOD_REPLY))
    diagnosis, usage = diagnose(*fixture("17-runtime-attribute-error"), CONFIG, client)
    assert diagnosis.culprit_file == "shop/config.py"
    assert usage.calls == 2
    assert "invalid" in client.calls[1]["messages"][-1]["content"]


def test_diagnose_retries_when_reply_is_cut_off():
    # Small models in JSON mode can loop; a reply that hits the token cap must not be trusted.
    client = FakeClient(('{"category": "lint"' + " " * 50, "length"), json.dumps(GOOD_REPLY))
    diagnosis, usage = diagnose(*fixture("17-runtime-attribute-error"), CONFIG, client)
    assert diagnosis.culprit_file == "shop/config.py"
    assert usage.calls == 2
    assert client.calls[0]["max_tokens"] == 512
    assert "cut off" in client.calls[1]["messages"][-1]["content"]


def test_diagnose_gives_up_after_two_invalid_replies():
    with pytest.raises(DiagnosisError):
        diagnose(*fixture("01-lint-unused-import"), CONFIG, FakeClient("nope", "still nope"))


def test_reasoning_effort_is_sent_when_configured():
    client = FakeClient(json.dumps(GOOD_REPLY))
    diagnose(*fixture("01-lint-unused-import"), LLMConfig(reasoning_effort="low"), client)
    assert client.calls[0]["reasoning_effort"] == "low"


def test_render_markdown():
    comment = render_markdown(parse_diagnosis(json.dumps(GOOD_REPLY)))
    assert "Runtime error" in comment and "`shop/config.py`" in comment and "90%" in comment


# --- config -----------------------------------------------------------------------


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)  # no .env here
    for var in ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "LLM_REASONING_EFFORT"):
        monkeypatch.delenv(var, raising=False)
    return monkeypatch


def test_config_defaults_to_local_llama_without_a_key(clean_env):
    config = LLMConfig.from_env()
    assert config.is_local and config.model.startswith("llama") and config.reasoning_effort is None


def test_config_remote_api_requires_a_key(clean_env):
    clean_env.setenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
    with pytest.raises(ConfigError):
        LLMConfig.from_env()
    clean_env.setenv("LLM_API_KEY", "k")
    assert not LLMConfig.from_env().is_local


def test_diagnose_retries_when_the_server_aborts_a_looping_reply():
    from openai import InternalServerError

    # Build the SDK's own error without a real HTTP response.
    abort = InternalServerError.__new__(InternalServerError)
    abort.message = "prediction aborted, token repeat limit reached"

    class AbortingClient(FakeClient):
        def _create(self, **kwargs):
            if not self.calls:
                self.calls.append(kwargs)
                raise abort
            return super()._create(**kwargs)

    client = AbortingClient(json.dumps(GOOD_REPLY))
    diagnosis, _ = diagnose(*fixture("17-runtime-attribute-error"), CONFIG, client)
    assert diagnosis.culprit_file == "shop/config.py"

    with pytest.raises(DiagnosisError, match="aborted"):

        class AlwaysAborting(FakeClient):
            def _create(self, **kwargs):
                raise abort

        diagnose(*fixture("17-runtime-attribute-error"), CONFIG, AlwaysAborting())
