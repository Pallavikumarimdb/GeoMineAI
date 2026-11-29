"""OpenAI-compatible async LLM client with retry, timeout, and secret-safe errors."""

from __future__ import annotations

import asyncio
import json
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from geomine_api.analyst.config import AnalystConfig


class AnalystUnavailableError(Exception):
    """Raised when the LLM backend is unconfigured or fails."""

    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments_raw: str


@dataclass
class LLMResult:
    content: str
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    model: str = ""


class LLMClient(Protocol):
    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        timeout_s: float,
    ) -> LLMResult: ...


def _retry_delay_s(resp: httpx.Response | None) -> float:
    if resp is not None:
        ra = resp.headers.get("Retry-After")
        if ra:
            try:
                return min(5.0, max(0.1, float(ra)))
            except ValueError:
                pass
    return random.uniform(0.25, 0.75)


class OpenAICompatibleLLM:
    """Plain httpx client against an OpenAI-compatible /chat/completions endpoint."""

    def __init__(self, cfg: AnalystConfig) -> None:
        self.cfg = cfg

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        timeout_s: float,
    ) -> LLMResult:
        if not self.cfg.is_configured:
            raise AnalystUnavailableError(
                "The AI mineral analyst is not configured.",
                hint="No LLM is configured",
            )

        url = f"{self.cfg.resolved_base_url}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.cfg.llm_api_key:
            headers["Authorization"] = f"Bearer {self.cfg.llm_api_key}"

        payload: dict[str, Any] = {
            "model": self.cfg.resolved_model,
            "messages": messages,
            "temperature": self.cfg.llm_temperature,
        }
        if tools:
            payload["tools"] = tools

        last_err = "LLM request failed."
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            for attempt in range(2):
                try:
                    resp = await client.post(url, headers=headers, json=payload)
                except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
                    last_err = f"LLM connection/timeout error: {type(exc).__name__}"
                    if attempt == 0:
                        await asyncio.sleep(_retry_delay_s(None))
                        continue
                    raise AnalystUnavailableError(
                        "The AI analyst is temporarily unavailable.",
                        hint=last_err,
                    ) from exc

                if resp.status_code in (401, 403):
                    raise AnalystUnavailableError(
                        "The AI analyst authentication failed.",
                        hint=f"Upstream LLM returned HTTP {resp.status_code}.",
                    )

                if resp.status_code == 429 or resp.status_code >= 500:
                    last_err = f"Upstream LLM returned HTTP {resp.status_code}."
                    if attempt == 0:
                        await asyncio.sleep(_retry_delay_s(resp))
                        continue
                    raise AnalystUnavailableError(
                        "The AI analyst is temporarily unavailable.",
                        hint=last_err,
                    )

                if resp.status_code >= 400:
                    raise AnalystUnavailableError(
                        "The AI analyst request was rejected.",
                        hint=f"Upstream LLM returned HTTP {resp.status_code}.",
                    )

                data = resp.json()
                choices = data.get("choices") or []
                if not choices:
                    raise AnalystUnavailableError(
                        "The AI analyst returned an empty response.",
                        hint="No choices returned by upstream LLM.",
                    )
                msg = choices[0].get("message") or {}
                raw_calls = msg.get("tool_calls") or []
                calls = [
                    ToolCallRequest(
                        id=str(tc.get("id") or f"call_{i}"),
                        name=str((tc.get("function") or {}).get("name") or ""),
                        arguments_raw=str((tc.get("function") or {}).get("arguments") or "{}"),
                    )
                    for i, tc in enumerate(raw_calls)
                ]
                return LLMResult(
                    content=str(msg.get("content") or ""),
                    tool_calls=calls,
                    model=str(data.get("model") or self.cfg.resolved_model),
                )

        raise AnalystUnavailableError("The AI analyst is temporarily unavailable.", hint=last_err)

    async def stream_complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        timeout_s: float,
        on_delta: Callable[[str], Awaitable[None]] | None = None,
    ) -> LLMResult:
        """Stream chat completions via SSE, invoking on_delta for each text token."""
        if not self.cfg.is_configured:
            raise AnalystUnavailableError(
                "The AI mineral analyst is not configured.",
                hint="No LLM is configured",
            )

        url = f"{self.cfg.resolved_base_url}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.cfg.llm_api_key:
            headers["Authorization"] = f"Bearer {self.cfg.llm_api_key}"

        payload: dict[str, Any] = {
            "model": self.cfg.resolved_model,
            "messages": messages,
            "temperature": self.cfg.llm_temperature,
            "stream": True,
        }
        if tools:
            payload["tools"] = tools

        last_err = "LLM request failed."
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            for attempt in range(2):
                content_parts: list[str] = []
                tc_acc: dict[int, dict[str, str]] = {}
                used_model = self.cfg.resolved_model
                try:
                    async with client.stream("POST", url, headers=headers, json=payload) as resp:
                        if resp.status_code in (401, 403):
                            raise AnalystUnavailableError(
                                "The AI analyst authentication failed.",
                                hint=f"Upstream LLM returned HTTP {resp.status_code}.",
                            )
                        if resp.status_code == 429 or resp.status_code >= 500:
                            last_err = f"Upstream LLM returned HTTP {resp.status_code}."
                            if attempt == 0:
                                await asyncio.sleep(_retry_delay_s(resp))
                                continue
                            raise AnalystUnavailableError(
                                "The AI analyst is temporarily unavailable.",
                                hint=last_err,
                            )
                        if resp.status_code >= 400:
                            raise AnalystUnavailableError(
                                "The AI analyst request was rejected.",
                                hint=f"Upstream LLM returned HTTP {resp.status_code}.",
                            )

                        async for line in resp.aiter_lines():
                            if not line or not line.startswith("data:"):
                                continue
                            raw = line[5:].strip()
                            if raw == "[DONE]":
                                break
                            try:
                                chunk = json.loads(raw)
                            except ValueError:
                                continue
                            if chunk.get("model"):
                                used_model = str(chunk["model"])
                            choices = chunk.get("choices") or []
                            if not choices:
                                continue
                            delta = choices[0].get("delta") or {}
                            tok = delta.get("content")
                            if isinstance(tok, str) and tok:
                                content_parts.append(tok)
                                if on_delta is not None:
                                    await on_delta(tok)
                            for tc in delta.get("tool_calls") or []:
                                idx = int(tc.get("index", 0))
                                entry = tc_acc.setdefault(
                                    idx, {"id": "", "name": "", "arguments": ""}
                                )
                                if tc.get("id"):
                                    entry["id"] = str(tc["id"])
                                fn = tc.get("function") or {}
                                if fn.get("name"):
                                    entry["name"] += str(fn["name"])
                                if fn.get("arguments"):
                                    entry["arguments"] += str(fn["arguments"])

                    calls = [
                        ToolCallRequest(
                            id=entry["id"] or f"call_{idx}",
                            name=entry["name"],
                            arguments_raw=entry["arguments"] or "{}",
                        )
                        for idx, entry in sorted(tc_acc.items())
                    ]
                    return LLMResult(
                        content="".join(content_parts),
                        tool_calls=calls,
                        model=used_model,
                    )
                except (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError) as exc:
                    if content_parts or tc_acc:
                        raise AnalystUnavailableError(
                            "The AI analyst stream was interrupted.",
                            hint=f"Upstream stream error: {type(exc).__name__}",
                        ) from exc
                    last_err = f"LLM connection/timeout error: {type(exc).__name__}"
                    if attempt == 0:
                        await asyncio.sleep(_retry_delay_s(None))
                        continue
                    raise AnalystUnavailableError(
                        "The AI analyst is temporarily unavailable.",
                        hint=last_err,
                    ) from exc

        raise AnalystUnavailableError("The AI analyst is temporarily unavailable.", hint=last_err)
