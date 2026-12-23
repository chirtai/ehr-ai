import logging
import time

import requests

from app.config import settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Any failure talking to the model: server down, timeout, bad HTTP status, bad payload."""


def chat(*, model: str, system: str, messages: list[dict], schema: dict | None = None,
         max_tokens: int = 300, temperature: float = 0.2, timeout: float | None = None) -> str:
    """Single entry point to the local LLM. Returns the raw text of the answer.

    If `schema` (JSON Schema) is given, Ollama constrains decoding so the output is valid
    JSON matching it. The caller must STILL validate the result (e.g. with Pydantic):
    a valid shape does not mean valid values.
    Tests replace this function with a scripted fake.
    """
    body = {
        "model": model,
        "stream": False,
        "keep_alive": "30m",                       # keep the model loaded between turns
        "messages": [{"role": "system", "content": system}] + messages,
        "options": {
            "num_ctx": settings.llm_num_ctx,       # keep identical across calls (avoids reloads)
            "temperature": temperature,
            "num_predict": max_tokens,
        },
    }
    if schema is not None:
        body["format"] = schema

    started = time.monotonic()
    try:
        r = requests.post(f"{settings.llm_base_url.rstrip('/')}/api/chat",
                          json=body, timeout=timeout or settings.llm_timeout)
        r.raise_for_status()
        content = r.json()["message"]["content"]
    except (requests.RequestException, KeyError, ValueError) as e:
        raise LLMError(f"LLM call failed: {e}") from e
    log.info("llm model=%s secs=%.1f", model, time.monotonic() - started)
    return content