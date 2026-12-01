"""Router for the grounded AI mineral analyst (/ask)."""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from geomine_api.analyst.config import AnalystConfig
from geomine_api.analyst.llm import AnalystUnavailableError
from geomine_api.analyst.loop import run_analyst_turn
from geomine_api.analyst.ratelimit import RateLimitExceeded
from geomine_api.errors import APIError
from geomine_api.schemas import AskRequest, AskResponse

router = APIRouter()


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/ask", response_model=AskResponse, tags=["analyst"])
async def ask(request: Request, body: AskRequest) -> Any:
    """Answer an exploration question using tool calls grounded in GeoMine API responses."""
    try:
        user_msg = body.resolved_message()
    except ValueError as exc:
        raise APIError(422, "invalid_parameter", str(exc)) from exc

    cfg: AnalystConfig = getattr(request.app.state, "analyst_cfg", None) or AnalystConfig.from_env()
    limiter = request.app.state.analyst_limiter
    sessions = request.app.state.analyst_sessions
    llm_client = getattr(request.app.state, "analyst_llm", None)

    if llm_client is None and not cfg.is_configured:
        raise APIError(
            503,
            "analyst_unavailable",
            "The AI mineral analyst is not configured.",
            hint="No LLM is configured",
        )

    client_ip = _client_ip(request)
    try:
        limiter.check_and_record(client_ip)
    except RateLimitExceeded as exc:
        raise APIError(429, "rate_limited", exc.message, hint=exc.hint) from exc

    sess, turn_limit_reached = sessions.get_or_create(body.conversation_id)
    if turn_limit_reached:
        raise APIError(
            422,
            "turn_limit_reached",
            "This conversation has reached the 10-turn limit.",
            hint="Clear the conversation to start a new session.",
        )

    sel_pt = None
    sel_model = None
    memory_notes = None
    previous_chats = None
    if body.context is not None:
        if body.context.selected_point is not None:
            sel_pt = (body.context.selected_point.lat, body.context.selected_point.lon)
        sel_model = body.context.selected_model
        memory_notes = body.context.memory_notes
        previous_chats = body.context.previous_chats

    history = (
        [{"role": m.role, "content": m.content} for m in body.history] if body.history else None
    )

    accept = request.headers.get("accept", "")
    if "text/event-stream" in accept:
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def _on_event(ev: dict[str, Any]) -> None:
            await queue.put(ev)

        async def _run() -> None:
            try:
                result = await run_analyst_turn(
                    app=request.app,
                    cfg=cfg,
                    session=sess,
                    sessions=sessions,
                    user_message=user_msg,
                    selected_point=sel_pt,
                    selected_model=sel_model,
                    history=history,
                    memory_notes=memory_notes,
                    previous_chats=previous_chats,
                    llm_client=llm_client,
                    on_event=_on_event,
                )
                await queue.put({"type": "done", "response": result})
            except AnalystUnavailableError as exc:
                await queue.put(
                    {
                        "type": "error",
                        "status": 503,
                        "code": "analyst_unavailable",
                        "message": exc.message,
                        "hint": exc.hint,
                    }
                )
            except Exception as exc:  # pragma: no cover - defensive stream guard
                await queue.put(
                    {
                        "type": "error",
                        "status": 500,
                        "code": "internal_error",
                        "message": str(exc) or "Analyst stream failed.",
                    }
                )
            finally:
                await queue.put(None)

        task = asyncio.create_task(_run())

        async def _event_stream() -> AsyncIterator[str]:
            try:
                while True:
                    item = await queue.get()
                    if item is None:
                        break
                    yield f"data: {json.dumps(item)}\n\n"
            finally:
                if not task.done():
                    task.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await task

        return StreamingResponse(
            _event_stream(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    try:
        result = await run_analyst_turn(
            app=request.app,
            cfg=cfg,
            session=sess,
            sessions=sessions,
            user_message=user_msg,
            selected_point=sel_pt,
            selected_model=sel_model,
            history=history,
            memory_notes=memory_notes,
            previous_chats=previous_chats,
            llm_client=llm_client,
        )
    except AnalystUnavailableError as exc:
        raise APIError(503, "analyst_unavailable", exc.message, hint=exc.hint) from exc

    return AskResponse(**result)
