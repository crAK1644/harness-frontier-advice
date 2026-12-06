"""mini-swe-agent's OpenRouter model with a longer HTTP timeout, a pinned provider and per-call usage logging, and
the same for EVREN's OpenAI-compatible gateway (notes/12).

Upstream `OpenRouterModel._query` hard-codes `timeout=60`; long reasoning calls would time out and be retried
(and possibly billed twice). `_query` below is upstream v2.4.6 with the timeout and the provider block changed.
"""

import fcntl
import json
import os
import random
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import requests
from minisweagent.exceptions import FormatError
from minisweagent.models.openrouter_model import (
    BASH_TOOL,
    OpenRouterAPIError,
    OpenRouterAuthenticationError,
    OpenRouterModel,
    OpenRouterModelConfig,
    OpenRouterRateLimitError,
)
from minisweagent.models.utils.actions_toolcall import parse_toolcall_actions

EVREN_PRICE = {"uncached_input": 0.10, "output": 0.20}  # $/M, reference list price (OpenCode catalog, 2026-11-03)
EVREN_MAX_TOKENS = 16384  # EVREN's output cap per call
EVREN_SLOTS = 4
"""EVREN requests in flight at once from this host, over every trial and probe: EVREN's per-account `fair_share` cap
while the model is busy (429 `fair_share_limit_exceeded`, `concurrency_limit: 4`, first seen 11-04). Waiting for a slot
here costs nothing; waiting in 429 retries starves the trials whose backoff has grown to 60 s."""
SLOT_DIR = Path(__file__).resolve().parents[1] / "jobs" / ".evren-slots"


def _free_slot():
    for i in range(EVREN_SLOTS):
        f = open(SLOT_DIR / f"{i}.lock", "w")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)  # released when the file closes or the process dies
            return f
        except BlockingIOError:
            f.close()
    return None


@contextmanager
def evren_slot():
    """Hold one of the host's EVREN_SLOTS request slots; yields the seconds waited for it."""
    SLOT_DIR.mkdir(parents=True, exist_ok=True)
    start = time.time()
    while (f := _free_slot()) is None:
        time.sleep(random.uniform(0.5, 1.5))  # waiters poll in random order, so none falls behind
    with f:
        yield time.time() - start


class PinnedOpenRouterModelConfig(OpenRouterModelConfig):
    timeout: int = 600
    """HTTP timeout in seconds for one completion request."""
    provider: dict[str, Any] = {}
    """OpenRouter provider routing block, sent as `provider` in every request."""
    usage_log: Path | None = None
    """JSONL file that gets one line per model call (tokens, cost, provider, latency)."""


class OpenRouterCreditsError(OpenRouterAuthenticationError):
    """HTTP 402, out of credits. As an auth error, mini does not retry it and the agent re-raises it, so the trial
    is errored (re-run it after topping up) instead of graded as-is."""


class PinnedOpenRouterModel(OpenRouterModel):
    def __init__(self, **kwargs):
        self.config = PinnedOpenRouterModelConfig(**kwargs)
        self._api_url = "https://openrouter.ai/api/v1/chat/completions"
        self._api_key = os.getenv("OPENROUTER_API_KEY", "")  # host-side only; the sandbox never sees it
        p = self.config.provider
        if p and (p.get("allow_fallbacks") is not False or not p.get("order")):
            raise ValueError("provider block must pin `order` and set allow_fallbacks: false")

    def _query(self, messages: list[dict[str, str]], **kwargs):
        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "tools": [BASH_TOOL],
            "usage": {"include": True},
            **(self.config.model_kwargs | kwargs),
        }
        if self.config.provider:
            payload["provider"] = self.config.provider
        try:
            response = requests.post(
                self._api_url, headers=headers, data=json.dumps(payload), timeout=self.config.timeout
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if response.status_code == 401:
                raise OpenRouterAuthenticationError("Authentication failed (OPENROUTER_API_KEY).") from e
            if response.status_code == 402:
                raise OpenRouterCreditsError(f"Out of OpenRouter credits (HTTP 402): {response.text[:300]}") from e
            if response.status_code == 429:
                raise OpenRouterRateLimitError("Rate limit exceeded") from e
            raise OpenRouterAPIError(f"HTTP {response.status_code}: {response.text}") from e
        except requests.exceptions.RequestException as e:
            raise OpenRouterAPIError(f"Request failed: {e}") from e

    def query(self, messages: list[dict[str, str]], **kwargs) -> dict:
        start = time.time()
        try:
            message = super().query(messages, **kwargs)
        except FormatError as e:  # billed too, so log it before mini handles the error
            self._log(e.messages[0]["extra"], start)
            raise
        self._log(message["extra"], start)
        return message

    def _log(self, extra: dict, start: float) -> None:
        extra["usage_log"] = usage_summary(extra.get("response") or {}, latency=time.time() - start)
        if self.config.usage_log:
            with open(self.config.usage_log, "a") as f:
                f.write(json.dumps(extra["usage_log"]) + "\n")


def usage_summary(response: dict, latency: float) -> dict:
    usage = response.get("usage") or {}
    choice = (response.get("choices") or [{}])[0]
    return {
        "t": time.time(),
        "latency_s": round(latency, 2),
        "slot_wait_s": response.get("slot_wait_s", 0.0),  # part of latency_s: queued for an EVREN slot
        "provider": response.get("provider"),
        "model": response.get("model"),
        "prompt_tokens": usage.get("prompt_tokens", 0),
        "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
        "completion_tokens": usage.get("completion_tokens", 0),
        "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0),
        "cost": usage.get("cost", 0.0),
        "finish_reason": choice.get("finish_reason"),
        "routed_model": (usage.get("evren") or {}).get("routed_model"),
        "ratelimit": response.get("ratelimit"),
    }


class EvrenFatalError(OpenRouterAuthenticationError):
    """401/403 from EVREN (403 `terms_not_accepted` after a terms change) or another model served. As an auth error
    it is not retried and the agent re-raises it: the trial is errored. Only the user may accept new terms."""


class EvrenUnavailableError(OpenRouterAPIError):
    """429, 5xx or no answer. mini retries it with backoff; once retries run out the agent re-raises it, so the trial
    is errored and re-run instead of graded as-is (notes/12 §4)."""


class EvrenQuotaError(OpenRouterAuthenticationError):
    """EVREN's daily quota is spent. Not retried here: the trial is errored, and the launcher re-runs it after the
    03:00 reset without using a retry (launch.py QUOTA)."""


def quota_spent(response) -> bool:
    """A 429 for the day's quota, not for the busy-model cap: its error code or scope names the quota or the day, or
    `x-evren-daily-remaining-tokens` is ≤ 0. (EVREN documents no code for it; fair-share 429s say `fair_share`.)"""
    try:
        error = response.json().get("error") or {}
    except ValueError:
        error = {}
    what = f"{error.get('code')} {(error.get('evren') or {}).get('limit_scope')}".lower()
    left = response.headers.get("x-evren-daily-remaining-tokens")
    return "quota" in what or "daily" in what or (left is not None and float(left) <= 0)


class EvrenModelConfig(OpenRouterModelConfig):
    timeout: int = 1800
    """HTTP timeout in seconds for one completion request (16K tokens at 10 tok/s take ~27 minutes)."""
    usage_log: Path | None = None
    """JSONL file that gets one line per model call (tokens, cost, model, latency, x-ratelimit-* headers)."""


class EvrenModel(PinnedOpenRouterModel):
    """URL and key from env, model id pinned, no provider block, `max_tokens` at EVREN's cap, cost at the reference
    price, and a reply cut by `max_tokens` handled as a format error (the loop nudges)."""

    def __init__(self, **kwargs):
        self.config = EvrenModelConfig(**kwargs)
        self._api_url = os.environ["EVREN_BASE_URL"].rstrip("/") + "/chat/completions"
        self._api_key = os.getenv("EVREN_API_KEY", "")  # host-side only; the sandbox never sees it
        self.slot_wait = 0.0  # seconds queued for a request slot so far; the safety stop leaves them out

    def _query(self, messages: list[dict[str, str]], **kwargs):
        payload = {"model": self.config.model_name, "messages": messages, "tools": [BASH_TOOL],
                   "max_tokens": EVREN_MAX_TOKENS, **(self.config.model_kwargs | kwargs)}
        payload["max_tokens"] = min(payload["max_tokens"], EVREN_MAX_TOKENS)
        headers = {"X-API-Key": self._api_key, "Content-Type": "application/json"}
        try:
            with evren_slot() as waited:
                self.slot_wait += waited
                response = requests.post(self._api_url, headers=headers, data=json.dumps(payload),
                                         timeout=self.config.timeout)
        except requests.exceptions.RequestException as e:
            raise EvrenUnavailableError(f"Request failed: {e}") from e
        if response.status_code in (401, 403):
            raise EvrenFatalError(f"HTTP {response.status_code}: {response.text[:500]}")
        if response.status_code == 429 and quota_spent(response):
            raise EvrenQuotaError(f"EVREN daily quota spent: {response.text[:300]}")
        if response.status_code == 429 or response.status_code >= 500:
            raise EvrenUnavailableError(f"HTTP {response.status_code}: {response.text[:500]}")
        if response.status_code != 200:
            raise OpenRouterAPIError(f"HTTP {response.status_code}: {response.text[:1000]}")
        body = response.json()
        if not str(body.get("model")).endswith(self.config.model_name):  # EVREN answers "qwen/<id>"
            raise EvrenFatalError(f"asked for {self.config.model_name}, got {body.get('model')}: a protocol deviation")
        usage = body.setdefault("usage", {})
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        usage["cost"] = max((usage.get("prompt_tokens", 0) - cached) * EVREN_PRICE["uncached_input"]
                            + usage.get("completion_tokens", 0) * EVREN_PRICE["output"], 1e-6) / 1e6  # mini needs > 0
        body["ratelimit"] = {k.lower(): v for k, v in response.headers.items()  # x-evren-*: the daily quota left
                             if k.lower().startswith(("x-ratelimit", "x-evren"))}
        body["slot_wait_s"] = round(waited, 1)
        return body

    def _parse_actions(self, response: dict) -> list[dict]:
        if response["choices"][0].get("finish_reason") == "length":  # raises FormatError with mini's truncation text
            parse_toolcall_actions([], format_error_template=self.config.format_error_template,
                                   template_kwargs={"finish_reason": "length"})
        return super()._parse_actions(response)
