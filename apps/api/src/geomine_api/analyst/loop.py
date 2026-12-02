"""Tool-calling analyst loop with grounding verification, repair round, and fallback."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI

from geomine_api.analyst.config import AnalystConfig
from geomine_api.analyst.fallback import build_fallback_answer
from geomine_api.analyst.grounding import GroundednessResult, check_groundedness
from geomine_api.analyst.llm import AnalystUnavailableError, LLMClient, OpenAICompatibleLLM
from geomine_api.analyst.prompts import PROMPT_VERSION, SYSTEM_PROMPT
from geomine_api.analyst.sessions import SessionState, SessionStore
from geomine_api.analyst.tools import TOOL_SCHEMAS, ToolCallRecord, ToolExecutor


async def run_analyst_turn(
    *,
    app: FastAPI,
    cfg: AnalystConfig,
    session: SessionState,
    sessions: SessionStore,
    user_message: str,
    selected_point: tuple[float, float] | None = None,
    selected_model: str | None = None,
    history: list[dict[str, str]] | None = None,
    memory_notes: list[str] | None = None,
    previous_chats: list[str] | None = None,
    llm_client: LLMClient | None = None,
    on_event: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Run one analyst conversation turn with per-session serialization."""
    async with session.lock:
        return await _run_analyst_turn_locked(
            app=app,
            cfg=cfg,
            session=session,
            sessions=sessions,
            user_message=user_message,
            selected_point=selected_point,
            selected_model=selected_model,
            history=history,
            memory_notes=memory_notes,
            previous_chats=previous_chats,
            llm_client=llm_client,
            on_event=on_event,
        )


async def _run_analyst_turn_locked(
    *,
    app: FastAPI,
    cfg: AnalystConfig,
    session: SessionState,
    sessions: SessionStore,
    user_message: str,
    selected_point: tuple[float, float] | None = None,
    selected_model: str | None = None,
    history: list[dict[str, str]] | None = None,
    memory_notes: list[str] | None = None,
    previous_chats: list[str] | None = None,
    llm_client: LLMClient | None = None,
    on_event: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Run one analyst conversation turn with tool execution and groundedness check."""
    t_start = time.perf_counter()
    llm_ms = 0.0
    tools_ms = 0.0

    client: LLMClient = llm_client or OpenAICompatibleLLM(cfg)
    executor = ToolExecutor(app)

    if session.turns == 0 and history:
        sessions.seed_history(session, history)

    clean_memories = [m.strip()[:300] for m in (memory_notes or []) if m and m.strip()][:20]
    clean_prev_chats = [c.strip()[:400] for c in (previous_chats or []) if c and c.strip()][:8]

    system_content = SYSTEM_PROMPT
    if clean_memories or clean_prev_chats:
        extra_sections: list[str] = []
        if clean_memories:
            mem_lines = "\n".join(f"- {m}" for m in clean_memories)
            extra_sections.append(f"Saved user memory notes:\n{mem_lines}")
        if clean_prev_chats:
            prev_lines = "\n".join(f"- {c}" for c in clean_prev_chats)
            extra_sections.append(
                "Recent previous chat sessions (call tools before citing any numbers):\n"
                f"{prev_lines}"
            )
        system_content = f"{SYSTEM_PROMPT}\n\n[User Memory & Previous Chats]\n" + "\n\n".join(
            extra_sections
        )

    ctx_parts: list[str] = []
    if selected_point is not None:
        ctx_parts.append(
            f"context.selected_point=({selected_point[0]:.6f}, {selected_point[1]:.6f})"
        )
    if selected_model:
        ctx_parts.append(f"context.selected_model={selected_model}")
    user_content = (
        user_message if not ctx_parts else f"[Context: {'; '.join(ctx_parts)}]\n{user_message}"
    )

    messages: list[dict[str, Any]] = [{"role": "system", "content": system_content}]
    messages.extend(session.messages)
    new_messages: list[dict[str, Any]] = [{"role": "user", "content": user_content}]
    messages.extend(new_messages)

    records: list[ToolCallRecord] = []
    new_tool_outputs: list[str] = []
    draft_answer = ""
    used_model = cfg.resolved_model

    async def emit(ev: dict[str, Any]) -> None:
        if on_event is not None:
            await on_event(ev)

    async def call_llm(
        msgs: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        timeout_s: float,
    ) -> Any:
        stream_fn = getattr(client, "stream_complete", None)
        if on_event is not None and callable(stream_fn):

            async def _on_delta(tok: str) -> None:
                await emit({"type": "delta", "text": tok})

            return await stream_fn(
                messages=msgs,
                tools=tools,
                timeout_s=timeout_s,
                on_delta=_on_delta,
            )
        return await client.complete(messages=msgs, tools=tools, timeout_s=timeout_s)

    for _round in range(cfg.max_rounds):
        elapsed = time.perf_counter() - t_start
        remaining = cfg.total_timeout_s - elapsed
        if remaining <= 0.1:
            raise AnalystUnavailableError(
                "The AI analyst exceeded its total time budget.",
                hint="Try a shorter question or inspect cells directly on the map.",
            )

        await emit({"type": "status", "text": "Thinking..." if _round == 0 else "Synthesizing..."})
        t_llm = time.perf_counter()
        result = await call_llm(messages, TOOL_SCHEMAS, min(cfg.llm_timeout_s, remaining))
        llm_ms += (time.perf_counter() - t_llm) * 1000.0
        if result.model:
            used_model = result.model

        if not result.tool_calls:
            draft_answer = result.content.strip()
            break

        assistant_msg: dict[str, Any] = {
            "role": "assistant",
            "content": result.content or "",
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": tc.arguments_raw},
                }
                for tc in result.tool_calls
            ],
        }
        messages.append(assistant_msg)
        new_messages.append(assistant_msg)

        remaining_calls = max(0, cfg.max_tool_calls - len(records))
        calls_to_run = result.tool_calls[:remaining_calls]
        skipped_calls = result.tool_calls[remaining_calls:]

        for tc in calls_to_run:
            await emit({"type": "tool_start", "name": tc.name})

        t_tools = time.perf_counter()
        executed = await asyncio.gather(
            *[executor.execute(tc.name, tc.arguments_raw) for tc in calls_to_run]
        )
        tools_ms += (time.perf_counter() - t_tools) * 1000.0

        for tc, rec in zip(calls_to_run, executed, strict=True):
            records.append(rec)
            new_tool_outputs.append(rec.raw_output)
            tmsg = {"role": "tool", "tool_call_id": tc.id, "content": rec.raw_output}
            messages.append(tmsg)
            new_messages.append(tmsg)
            await emit({"type": "tool_done", "record": rec.to_public_dict()})

        for tc in skipped_calls:
            cap_msg = '{"error":{"code":"tool_call_cap","message":"Max tool calls reached."}}'
            tmsg = {"role": "tool", "tool_call_id": tc.id, "content": cap_msg}
            messages.append(tmsg)
            new_messages.append(tmsg)
    else:
        # Hit max_rounds without a final text answer; force one final text-only completion.
        await emit({"type": "status", "text": "Finalizing answer..."})
        t_llm = time.perf_counter()
        result = await call_llm(
            messages,
            [],
            min(cfg.llm_timeout_s, max(1.0, cfg.total_timeout_s - (time.perf_counter() - t_start))),
        )
        llm_ms += (time.perf_counter() - t_llm) * 1000.0
        if result.model:
            used_model = result.model
        draft_answer = result.content.strip()

    all_tool_outputs = session.tool_outputs + new_tool_outputs
    all_user_msgs = session.user_messages + clean_memories + [user_message]
    repair_rounds = 0
    fallback_used = False

    if not draft_answer:
        if records:
            fallback_used = True
            final_answer = build_fallback_answer(records, user_message=user_message)
            grounded = GroundednessResult(
                checked=True,
                passed=False,
                n_numbers=0,
                ungrounded_numbers=[],
                notes=(
                    "LLM returned an empty response; deterministic fallback returned "
                    "from verified tool outputs."
                ),
            )
        else:
            raise AnalystUnavailableError(
                "The AI analyst returned an empty response.",
                hint="Upstream LLM returned empty content. Try another model or retry.",
            )
    else:
        grounded = check_groundedness(
            draft_answer,
            all_tool_outputs,
            user_messages=all_user_msgs,
            selected_point=selected_point,
        )
        final_answer = draft_answer
        if not grounded.passed:
            repair_rounds = 1
            await emit({"type": "status", "text": "Verifying and repairing figures..."})
            repair_prompt = (
                f"Your draft contained ungrounded numbers not found in tool outputs: "
                f"{grounded.ungrounded_numbers}. Rewrite your answer using ONLY exact numbers from "
                f"the tool outputs above, or remove the ungrounded numbers."
            )
            repair_messages = messages + [
                {"role": "assistant", "content": draft_answer},
                {"role": "user", "content": repair_prompt},
            ]
            remaining = max(1.0, cfg.total_timeout_s - (time.perf_counter() - t_start))
            t_llm = time.perf_counter()
            repaired = await client.complete(
                messages=repair_messages,
                tools=[],
                timeout_s=min(cfg.llm_timeout_s, remaining),
            )
            llm_ms += (time.perf_counter() - t_llm) * 1000.0
            repaired_text = repaired.content.strip()
            grounded_repaired = check_groundedness(
                repaired_text,
                all_tool_outputs,
                user_messages=all_user_msgs,
                selected_point=selected_point,
            )
            if grounded_repaired.passed and repaired_text:
                final_answer = repaired_text
                grounded = grounded_repaired
            else:
                fallback_used = True
                final_answer = build_fallback_answer(records, user_message=user_message)
                grounded = GroundednessResult(
                    checked=True,
                    passed=False,
                    n_numbers=grounded_repaired.n_numbers,
                    ungrounded_numbers=grounded_repaired.ungrounded_numbers,
                    notes=(
                        "Repair failed; deterministic fallback returned from verified tool outputs."
                    ),
                )

    final_msg = {"role": "assistant", "content": final_answer}
    new_messages.append(final_msg)
    sessions.save_turn(session, new_messages, new_tool_outputs, user_message)

    total_ms = (time.perf_counter() - t_start) * 1000.0
    return {
        "conversation_id": session.conversation_id,
        "answer": final_answer,
        "tool_calls": [r.to_public_dict() for r in records],
        "groundedness": {
            "checked": grounded.checked,
            "passed": grounded.passed,
            "n_numbers": grounded.n_numbers,
            "ungrounded_numbers": grounded.ungrounded_numbers,
            "notes": grounded.notes,
        },
        "model": used_model,
        "prompt_version": PROMPT_VERSION,
        "repair_rounds": repair_rounds,
        "fallback_used": fallback_used,
        "timings": {
            "llm_ms": round(llm_ms, 1),
            "tools_ms": round(tools_ms, 1),
            "total_ms": round(total_ms, 1),
        },
    }
