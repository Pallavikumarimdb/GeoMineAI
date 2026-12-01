"""In-memory conversation session store with TTL and turn/capacity caps."""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class SessionState:
    conversation_id: str
    created_at: float
    updated_at: float
    turns: int = 0
    messages: list[dict[str, Any]] = field(default_factory=list)
    tool_outputs: list[str] = field(default_factory=list)
    user_messages: list[str] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class SessionStore:
    """Thread-safe in-memory session store with TTL, turn/capacity caps, and sliding window."""

    def __init__(
        self,
        ttl_s: float = 1800.0,
        max_sessions: int = 200,
        max_turns: int | None = 10,
        max_history_messages: int = 36,
    ) -> None:
        self.ttl_s = ttl_s
        self.max_sessions = max_sessions
        self.max_turns = max_turns
        self.max_history_messages = max_history_messages
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionState] = {}

    def _evict_locked(self, now: float) -> None:
        expired = [k for k, v in self._sessions.items() if now - v.updated_at > self.ttl_s]
        for k in expired:
            del self._sessions[k]
        if self.max_sessions <= 0:
            self._sessions.clear()
            return
        while len(self._sessions) >= self.max_sessions:
            oldest_key = min(self._sessions, key=lambda k: self._sessions[k].updated_at)
            del self._sessions[oldest_key]

    @staticmethod
    def _trim_messages_locked(
        messages: list[dict[str, Any]],
        max_messages: int,
    ) -> list[dict[str, Any]]:
        """Trim oldest complete turns so tool-call groups stay intact."""
        if max_messages <= 0 or len(messages) <= max_messages:
            return messages
        start_idx = len(messages) - max_messages
        while start_idx < len(messages) and messages[start_idx].get("role") != "user":
            start_idx += 1
        if start_idx >= len(messages):
            return messages[-max_messages:]
        return messages[start_idx:]

    def get_or_create(self, conversation_id: str | None) -> tuple[SessionState, bool]:
        """Return (session, turn_limit_reached)."""
        now = time.monotonic()
        with self._lock:
            self._evict_locked(now)
            if conversation_id and conversation_id in self._sessions:
                sess = self._sessions[conversation_id]
                sess.updated_at = now
                if self.max_turns is not None and sess.turns >= self.max_turns:
                    return sess, True
                return sess, False

            cid = conversation_id or str(uuid.uuid4())
            sess = SessionState(conversation_id=cid, created_at=now, updated_at=now)
            self._sessions[cid] = sess
            return sess, False

    def seed_history(
        self,
        sess: SessionState,
        history_messages: list[dict[str, str]],
    ) -> None:
        """Hydrate an empty session from client chat history (e.g. after restart or TTL)."""
        with self._lock:
            if sess.turns > 0 or sess.messages:
                return
            for msg in history_messages:
                role = msg.get("role")
                content = (msg.get("content") or "").strip()
                if role in ("user", "assistant") and content:
                    sess.messages.append({"role": role, "content": content})
                    if role == "user":
                        sess.user_messages.append(content)
            sess.messages = self._trim_messages_locked(sess.messages, self.max_history_messages)
            sess.updated_at = time.monotonic()

    def save_turn(
        self,
        sess: SessionState,
        new_messages: list[dict[str, Any]],
        new_tool_outputs: list[str],
        user_text: str,
    ) -> None:
        with self._lock:
            sess.turns += 1
            sess.updated_at = time.monotonic()
            sess.messages.extend(new_messages)
            sess.messages = self._trim_messages_locked(sess.messages, self.max_history_messages)
            sess.tool_outputs.extend(new_tool_outputs)
            sess.user_messages.append(user_text)
            if self.max_history_messages > 0:
                if len(sess.tool_outputs) > self.max_history_messages:
                    sess.tool_outputs = sess.tool_outputs[-self.max_history_messages :]
                if len(sess.user_messages) > self.max_history_messages:
                    sess.user_messages = sess.user_messages[-self.max_history_messages :]
