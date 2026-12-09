"""LLM API integration: Google Gemini over plain REST (free tier).

Free-tier protection built in:
  * one shared rate limiter for every agent (LLM_RPM requests per minute)
  * 429 -> waits the retryDelay Google sends, then retries
  * 500/503 (Google overloaded) or 404 (model renamed) -> switches to the next model at once
  * always asks for JSON and repairs answers wrapped in ``` fences

Every caller uses one method:  await llm.json(system, prompt, model=..., purpose=...)
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections import Counter
from typing import Any, Optional

import httpx

from .config import settings

log = logging.getLogger("humanpath.ai.llm")
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMError(RuntimeError):
    """The model could not give a usable answer. Callers fall back to rule-based behaviour."""


def parse_json_loose(text: str) -> Any:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip(), flags=re.S)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for o, c in (("{", "}"), ("[", "]")):
        a, b = text.find(o), text.rfind(c)
        if a != -1 and b > a:
            try:
                return json.loads(text[a: b + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError(f"model did not return JSON: {text[:200]!r}")


class RateLimiter:
    """Spaces calls evenly so all agents together stay under `rpm`."""

    def __init__(self, rpm: int) -> None:
        self.interval = 60.0 / max(rpm, 1)
        self._lock = asyncio.Lock()
        self._next = 0.0

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            if self._next > now:
                await asyncio.sleep(self._next - now)
            self._next = max(now, self._next) + self.interval


class BaseLLM:
    def __init__(self) -> None:
        self.usage: Counter = Counter()

    async def json(self, system: str, prompt: str, *, model: Optional[str] = None, purpose: str = "") -> Any:
        raise NotImplementedError

    async def aclose(self) -> None:
        pass


class GeminiLLM(BaseLLM):
    def __init__(self, api_key: str) -> None:
        super().__init__()
        if not api_key:
            raise LLMError("GEMINI_API_KEY is missing (free key: https://aistudio.google.com/apikey)")
        self.api_key = api_key
        self.limiter = RateLimiter(settings.rpm)
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def client(self) -> httpx.AsyncClient:
        # created lazily inside the running event loop
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(settings.timeout_s))
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()

    @staticmethod
    def _retry_delay(resp: httpx.Response, attempt: int) -> float:
        try:
            for d in resp.json().get("error", {}).get("details", []):
                if "retryDelay" in d:
                    return min(float(str(d["retryDelay"]).rstrip("s")) + 1, 60)
        except Exception:
            pass
        return min(2 ** attempt * 2, 30)

    async def _call(self, model: str, body: dict) -> dict:
        url = GEMINI_URL.format(model=model)
        for attempt in range(settings.max_retries):
            await self.limiter.wait()
            try:
                resp = await self.client.post(url, json=body, headers={"x-goog-api-key": self.api_key})
            except httpx.HTTPError as e:
                log.warning("network problem on %s: %s %s", model, type(e).__name__, e or "(no details)")
                if attempt >= 1:
                    raise TimeoutError(f"{model}: {type(e).__name__}") from e
                await asyncio.sleep(2)
                continue
            if resp.status_code == 200:
                return resp.json()
            if resp.status_code in (400, 401, 403):
                raise LLMError(f"Gemini {resp.status_code}: {resp.text[:300]}")
            if resp.status_code == 404:
                raise LookupError(f"model {model} not found")
            if resp.status_code >= 500 and attempt >= 1:
                raise TimeoutError(f"{model} overloaded (HTTP {resp.status_code})")
            delay = self._retry_delay(resp, attempt)
            log.warning("Gemini %s on %s, retry in %.0fs", resp.status_code, model, delay)
            await asyncio.sleep(delay)
        raise TimeoutError(f"{model} still limited after {settings.max_retries} tries")

    async def json(self, system: str, prompt: str, *, model: Optional[str] = None, purpose: str = "") -> Any:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": settings.temperature},
        }
        first = model or settings.agent_model
        chain = [first] + [m for m in settings.fallback_models if m != first]
        last: Exception | None = None
        for m in chain:
            for parse_try in range(2):
                try:
                    data = await self._call(m, body)
                    self.usage["calls"] += 1
                    self.usage[f"calls:{purpose or 'other'}"] += 1
                    meta = data.get("usageMetadata", {})
                    self.usage["input_tokens"] += meta.get("promptTokenCount", 0)
                    self.usage["output_tokens"] += meta.get("candidatesTokenCount", 0)
                    cands = data.get("candidates") or []
                    if not cands:
                        raise LLMError(f"no answer (blocked?): {json.dumps(data)[:200]}")
                    text = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []))
                    return parse_json_loose(text)
                except (LookupError, TimeoutError) as e:
                    last = e
                    log.warning("%s -> next model", e)
                    break
                except LLMError as e:
                    if "JSON" in str(e) and parse_try == 0:
                        last = e
                        continue
                    raise
        self.usage["failed"] += 1
        raise LLMError(f"all Gemini models failed: {last}")


class ScriptedLLM(BaseLLM):
    """Offline stand-in for tests: answers from a function (system, prompt, purpose) -> dict."""

    def __init__(self, fn) -> None:
        super().__init__()
        self.fn = fn

    async def json(self, system: str, prompt: str, *, model: Optional[str] = None, purpose: str = "") -> Any:
        self.usage["calls"] += 1
        self.usage[f"calls:{purpose or 'other'}"] += 1
        out = self.fn(system, prompt, purpose)
        if isinstance(out, Exception):
            raise out
        return out
