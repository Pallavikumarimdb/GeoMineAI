"""In-memory conversation session store with TTL and turn/capacity caps."""

from __future__ import annotations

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


class SessionStore:
    """Thread-safe in-memory session store (TTL 30 min, max 200 sessions, max 10 turns)."""

    def __init__(
        self,
        ttl_s: float = 1800.0,
        max_sessions: int = 200,
        max_turns: int = 10,
    ) -> None:
        self.ttl_s = ttl_s
        self.max_sessions = max_sessions
        self.max_turns = max_turns
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionState] = {}

    def _evict_locked(self, now: float) -> None:
        expired = [k for k, v in self._sessions.items() if now - v.updated_at > self.ttl_s]
        for k in expired:
            del self._sessions[k]
        while len(self._sessions) >= self.max_sessions:
            oldest_key = min(self._sessions, key=lambda k: self._sessions[k].updated_at)
            del self._sessions[oldest_key]

    def get_or_create(self, conversation_id: str | None) -> tuple[SessionState, bool]:
        """Return (session, turn_limit_reached)."""
        now = time.monotonic()
        with self._lock:
            self._evict_locked(now)
            if conversation_id and conversation_id in self._sessions:
                sess = self._sessions[conversation_id]
                sess.updated_at = now
                if sess.turns >= self.max_turns:
                    return sess, True
                return sess, False

            cid = conversation_id or str(uuid.uuid4())
            sess = SessionState(conversation_id=cid, created_at=now, updated_at=now)
            self._sessions[cid] = sess
            return sess, False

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
            sess.tool_outputs.extend(new_tool_outputs)
            sess.user_messages.append(user_text)
