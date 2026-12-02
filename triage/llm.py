"""LLM client configuration.

The default is a local Llama model served by Ollama: free, offline, no API key.
Any OpenAI-compatible endpoint also works (Groq, Gemini, OpenRouter...): set
LLM_BASE_URL, LLM_MODEL and LLM_API_KEY in .env (see .env.example).
"""

import os
from dataclasses import dataclass
from urllib.parse import urlparse

from dotenv import load_dotenv
from openai import APIConnectionError, APITimeoutError, NotFoundError, OpenAI

OLLAMA_BASE_URL = "http://localhost:11434/v1"
DEFAULT_MODEL = "llama3.2:3b"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class LLMConfig:
    base_url: str = OLLAMA_BASE_URL
    model: str = DEFAULT_MODEL
    # Ollama ignores the key, but the OpenAI client needs a non-empty value.
    api_key: str = "ollama"
    # Only for models that "think" before answering (e.g. gpt-oss on Groq). Llama doesn't.
    reasoning_effort: str | None = None

    @property
    def is_local(self) -> bool:
        return urlparse(self.base_url).hostname in LOCAL_HOSTS

    @classmethod
    def from_env(cls) -> "LLMConfig":
        load_dotenv()
        config = cls(
            base_url=os.environ.get("LLM_BASE_URL", "").strip() or OLLAMA_BASE_URL,
            model=os.environ.get("LLM_MODEL", "").strip() or DEFAULT_MODEL,
            api_key=os.environ.get("LLM_API_KEY", "").strip() or "ollama",
            reasoning_effort=os.environ.get("LLM_REASONING_EFFORT", "").strip() or None,
        )
        if not config.is_local and config.api_key == "ollama":
            raise ConfigError(f"LLM_API_KEY is not set, and {config.base_url} is a remote API that needs one.")
        return config

    def client(self) -> OpenAI:
        if self.is_local:
            # CPU inference is slow, but replies are capped (MAX_REPLY_TOKENS), so 5 minutes is plenty.
            # Retrying a slow request would only double the wait.
            return OpenAI(api_key=self.api_key, base_url=self.base_url, max_retries=0, timeout=300)
        # Remote free tiers rate-limit; the SDK retries 429s and honours Retry-After.
        return OpenAI(api_key=self.api_key, base_url=self.base_url, max_retries=6, timeout=120)


def explain_api_error(exc: Exception, config: LLMConfig) -> str:
    if isinstance(exc, APITimeoutError):  # subclass of APIConnectionError, so check it first
        return f"{config.model} did not answer within the timeout."
    if isinstance(exc, APIConnectionError) and config.is_local:
        return f"cannot reach Ollama at {config.base_url}. Start it with `ollama serve`."
    if isinstance(exc, NotFoundError) and config.is_local:
        return f"model {config.model!r} is not downloaded. Run `ollama pull {config.model}`."
    return f"error from {config.base_url}: {exc}"
