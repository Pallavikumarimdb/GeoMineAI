"""Unit tests for the grounded AI analyst, grounding checker, rate limits, sessions, and loop."""

from __future__ import annotations

import json
import time
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from geomine_api.analyst.config import AnalystConfig
from geomine_api.analyst.grounding import check_groundedness
from geomine_api.analyst.llm import (
    AnalystUnavailableError,
    LLMResult,
    OpenAICompatibleLLM,
    ToolCallRequest,
)
from geomine_api.analyst.loop import run_analyst_turn
from geomine_api.analyst.ratelimit import AnalystRateLimiter, RateLimitExceeded
from geomine_api.analyst.sessions import SessionStore
from geomine_api.analyst.tools import ToolExecutor


class ScriptedLLM:
    def __init__(self, responses: list[LLMResult | Exception]) -> None:
        self._responses = list(responses)
        self.calls: int = 0
        self.last_messages: list[dict[str, Any]] = []

    async def complete(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        timeout_s: float,
    ) -> LLMResult:
        self.calls += 1
        self.last_messages = list(messages)
        item = self._responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


# ---------------------------------------------------------------------------
# Groundedness unit tests (9.6)
# ---------------------------------------------------------------------------


def test_grounding_flags_fabricated_and_derived_numbers() -> None:
    tool_out = [json.dumps({"score": 87.35, "other": 10.0})]
    bad = check_groundedness("The score is 99.9.", tool_out)
    assert not bad.passed
    assert "99.9" in bad.ungrounded_numbers

    derived = check_groundedness("The difference is 77.35.", tool_out)
    assert not derived.passed
    assert "77.35" in derived.ungrounded_numbers


def test_grounding_rounding_percent_negatives_words_and_ranges() -> None:
    tool_out = [
        json.dumps(
            {
                "score": 87.35,
                "auc": 0.983,
                "lat": -20.7,
                "drivers": ["a", "b", "c"],
                "min": 10,
                "max": 20,
            }
        )
    ]
    res = check_groundedness(
        "1. At c_374_399 (-20.70), P3 and T1b (v1.0.0, GA-2020) have score 87.4, "
        "AUC 98%, three drivers, and range 10-20. See https://example.com/123.",
        tool_out,
        user_messages=["Check 140.5"],
        selected_point=(-20.7, 140.5),
    )
    assert res.passed, res.ungrounded_numbers
    res_ord = check_groundedness("87.4th percentile", tool_out)
    assert res_ord.passed, res_ord.ungrounded_numbers


# ---------------------------------------------------------------------------
# Rate limiter & SessionStore unit tests (9.9)
# ---------------------------------------------------------------------------


def test_rate_limiter_per_ip_and_daily_cap() -> None:
    lim = AnalystRateLimiter(per_ip_per_min=2, daily_cap=3)
    lim.check_and_record("1.2.3.4")
    lim.check_and_record("1.2.3.4")
    with pytest.raises(RateLimitExceeded):
        lim.check_and_record("1.2.3.4")
    lim.check_and_record("5.6.7.8")
    with pytest.raises(RateLimitExceeded):
        lim.check_and_record("9.9.9.9")


def test_session_store_ttl_cap_and_turn_limit() -> None:
    store = SessionStore(ttl_s=0.05, max_sessions=2, max_turns=2)
    s1, limit = store.get_or_create("s1")
    assert not limit
    store.save_turn(s1, [{"role": "user", "content": "hi"}], [], "hi")
    store.save_turn(s1, [{"role": "user", "content": "hi2"}], [], "hi2")
    _, limit2 = store.get_or_create("s1")
    assert limit2

    store.get_or_create("s2")
    store.get_or_create("s3")
    time.sleep(0.06)
    s4, _ = store.get_or_create("s4")
    assert s4.conversation_id == "s4"


# ---------------------------------------------------------------------------
# OpenAICompatibleLLM retry / 401 / no-key tests (9.9)
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_llm_no_key_returns_unavailable() -> None:
    llm = OpenAICompatibleLLM(AnalystConfig())
    with pytest.raises(AnalystUnavailableError) as exc:
        await llm.complete([{"role": "user", "content": "hi"}], [], 5.0)
    assert exc.value.hint == "No LLM is configured"


@pytest.mark.anyio
async def test_llm_401_not_retried_and_timeout_retried_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts = {"n": 0}

    class FakeClient:
        def __init__(self, timeout: float) -> None:
            pass

        async def __aenter__(self) -> FakeClient:
            return self

        async def __aexit__(self, *args: Any) -> None:
            pass

        async def post(self, *args: Any, **kwargs: Any) -> httpx.Response:
            attempts["n"] += 1
            return httpx.Response(401, json={"error": "bad key"})

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    llm = OpenAICompatibleLLM(AnalystConfig(llm_api_key="test-key"))
    with pytest.raises(AnalystUnavailableError):
        await llm.complete([{"role": "user", "content": "hi"}], [], 5.0)
    assert attempts["n"] == 1

    attempts["n"] = 0

    class TimeoutClient(FakeClient):
        async def post(self, *args: Any, **kwargs: Any) -> httpx.Response:
            attempts["n"] += 1
            raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "AsyncClient", TimeoutClient)
    with pytest.raises(AnalystUnavailableError):
        await llm.complete([{"role": "user", "content": "hi"}], [], 5.0)
    assert attempts["n"] == 2


# ---------------------------------------------------------------------------
# End-to-end loop + ToolExecutor + /ask route tests with synthetic fixtures
# ---------------------------------------------------------------------------


@pytest.mark.anyio
async def test_tool_executor_and_loop_with_scripted_llm(synthetic_client: TestClient) -> None:
    app = synthetic_client.app
    executor = ToolExecutor(app)
    rec_deps = await executor.execute("list_known_deposits", "{}")
    assert rec_deps.status == 200
    deps = json.loads(rec_deps.raw_output)["deposits"]
    lat, lon = deps[0]["lat"], deps[0]["lon"]

    rec_exp = await executor.execute("explain_location", json.dumps({"lat": lat, "lon": lon}))
    assert rec_exp.status == 200
    exp_json = json.loads(rec_exp.raw_output)
    assert "families" not in exp_json.get("contributions", {})

    sessions = SessionStore()
    sess, _ = sessions.get_or_create(None)
    scripted = ScriptedLLM(
        [
            LLMResult(
                content="",
                tool_calls=[
                    ToolCallRequest("c1", "unknown_tool", "{}"),
                    ToolCallRequest("c2", "get_cell_score", "{bad json"),
                ],
            ),
            LLMResult(
                content="",
                tool_calls=[
                    ToolCallRequest("c3", "get_cell_score", json.dumps({"lat": lat, "lon": lon}))
                ],
            ),
            LLMResult(
                content=(
                    f"Score at ({lat}, {lon}) is {exp_json['score']} "
                    f"({exp_json['percentile']}th percentile)."
                ),
            ),
        ]
    )
    res = await run_analyst_turn(
        app=app,
        cfg=AnalystConfig(llm_api_key="test", max_rounds=6, max_tool_calls=8),
        session=sess,
        sessions=sessions,
        user_message=f"Score at {lat}, {lon}?",
        llm_client=scripted,
    )
    assert res["groundedness"]["passed"] is True
    assert len(res["tool_calls"]) == 3
    assert res["tool_calls"][0]["status"] == 404
    assert res["tool_calls"][1]["status"] == 400
    assert res["tool_calls"][2]["status"] == 200


@pytest.mark.anyio
async def test_loop_repair_then_fallback(synthetic_client: TestClient) -> None:
    app = synthetic_client.app
    sessions = SessionStore()
    sess, _ = sessions.get_or_create(None)
    scripted = ScriptedLLM(
        [
            LLMResult(
                content="",
                tool_calls=[ToolCallRequest("c1", "get_validation_summary", "{}")],
            ),
            LLMResult(content="Fabricated AUC is 999.99."),
            LLMResult(content="Still fabricated 888.88."),
        ]
    )
    res = await run_analyst_turn(
        app=app,
        cfg=AnalystConfig(llm_api_key="test"),
        session=sess,
        sessions=sessions,
        user_message="How well does it work?",
        llm_client=scripted,
    )
    assert res["groundedness"]["passed"] is False
    assert res["answer"].startswith("I could not verify every figure in my draft")


def test_ask_route_rate_limit_and_response_shape(synthetic_client: TestClient) -> None:
    app = synthetic_client.app
    app.state.analyst_cfg = AnalystConfig(llm_api_key="test", per_ip_per_min=1, daily_cap=5)
    app.state.analyst_limiter = AnalystRateLimiter(per_ip_per_min=1, daily_cap=5)
    app.state.analyst_llm = ScriptedLLM([LLMResult(content="No tools needed for this.")])

    r1 = synthetic_client.post("/ask", json={"message": "What is the copper price?"})
    assert r1.status_code == 200
    body = r1.json()
    assert set(body.keys()) >= {
        "conversation_id",
        "answer",
        "tool_calls",
        "groundedness",
        "model",
        "timings",
    }

    r2 = synthetic_client.post("/ask", json={"message": "Second request"})
    assert r2.status_code == 429
    assert r2.json()["error"]["code"] == "rate_limited"


def test_session_sliding_window_and_ask_history_memory(synthetic_client: TestClient) -> None:
    store = SessionStore(max_turns=None, max_history_messages=4)
    sess, limit = store.get_or_create("sliding")
    assert not limit
    store.save_turn(
        sess,
        [
            {"role": "user", "content": "q1"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "t1"}]},
            {"role": "tool", "tool_call_id": "t1", "content": "{}"},
            {"role": "assistant", "content": "a1"},
        ],
        ["{}"],
        "q1",
    )
    store.save_turn(
        sess,
        [{"role": "user", "content": "q2"}, {"role": "assistant", "content": "a2"}],
        [],
        "q2",
    )
    assert len(sess.messages) <= 4
    assert sess.messages[0]["role"] == "user"

    app = synthetic_client.app
    llm = ScriptedLLM(
        [
            LLMResult(content="Continuing your Cloncurry analysis using your Tennant Creek focus."),
        ]
    )
    app.state.analyst_cfg = AnalystConfig(llm_api_key="test", per_ip_per_min=10, daily_cap=50)
    app.state.analyst_limiter = AnalystRateLimiter(per_ip_per_min=10, daily_cap=50)
    app.state.analyst_sessions = SessionStore(max_turns=None)
    app.state.analyst_llm = llm

    resp = synthetic_client.post(
        "/ask",
        json={
            "conversation_id": "restored-conv-1",
            "message": "Continue from our previous chat about Cloncurry",
            "history": [
                {"role": "user", "content": "Check Cloncurry (-20.7, 140.5)"},
                {"role": "assistant", "content": "Reviewed Cloncurry geology."},
            ],
            "context": {
                "selected_model": "baseline",
                "memory_notes": ["Focus on Tennant Creek targets"],
                "previous_chats": ["Chat 'Mount Isa': compared east region"],
            },
        },
    )
    assert resp.status_code == 200
    assert "Focus on Tennant Creek targets" in llm.last_messages[0]["content"]
    assert "Mount Isa" in llm.last_messages[0]["content"]
    assert llm.last_messages[1] == {"role": "user", "content": "Check Cloncurry (-20.7, 140.5)"}
    assert llm.last_messages[2] == {"role": "assistant", "content": "Reviewed Cloncurry geology."}


def test_fallback_includes_probability_refusal() -> None:
    from geomine_api.analyst.fallback import build_fallback_answer

    ans = build_fallback_answer(
        [],
        user_message=(
            "What is the probability of finding an economic IOCG mine here, "
            "and what tonnage should we expect?"
        ),
    )
    low = ans.lower()
    assert "cannot provide" in low
    assert "relative ranking" in low
    assert "not a probability" in low

    plain = build_fallback_answer([], user_message="What is the score here?")
    assert "cannot provide a probability" not in plain.lower()
