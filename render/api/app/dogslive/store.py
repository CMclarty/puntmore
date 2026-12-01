"""The newest live dogs state, in memory, and the stream that hands it out.

One Render instance (the register), so one process holds the state: a dict and the time it
arrived. Each open page waits on a future that the next post resolves; a post may come from the
event loop or a worker thread, so a waiter is woken through its own loop.
"""
from __future__ import annotations

import asyncio
import json
import threading
from datetime import datetime, timezone
from typing import AsyncIterator, Awaitable, Callable, Optional


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _wake(fut: asyncio.Future) -> None:
    if not fut.done():
        fut.set_result(None)


class LiveStore:
    """The latest state the Hub posted, with `received_at`; latest wins."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: Optional[dict] = None
        self._version = 0
        self._waiters: set[asyncio.Future] = set()

    def put(self, state: dict, now: Optional[datetime] = None) -> dict:
        """Keep `state` as the latest, stamped with the time it arrived, and wake every
        stream. Returns what is kept."""
        kept = {**state, "received_at": now or _now()}
        with self._lock:
            self._state = kept
            self._version += 1
            waiters, self._waiters = self._waiters, set()
        for fut in waiters:
            fut.get_loop().call_soon_threadsafe(_wake, fut)
        return kept

    def waiting(self) -> int:
        """How many streams are waiting for the next state (each open page has one)."""
        with self._lock:
            return len(self._waiters)

    def latest(self) -> tuple[Optional[dict], int]:
        with self._lock:
            return self._state, self._version

    async def wait_newer(self, version: int, timeout: float) -> bool:
        """True once a state newer than `version` is held; False after `timeout` seconds."""
        fut = asyncio.get_running_loop().create_future()
        with self._lock:
            if self._version != version:
                return True
            self._waiters.add(fut)
        try:
            await asyncio.wait_for(fut, timeout)
            return True
        except asyncio.TimeoutError:
            return False
        finally:
            with self._lock:
                self._waiters.discard(fut)


def message(state: Optional[dict], now: Optional[datetime] = None) -> dict:
    """What the page is sent: the state (or None before any post) and Render's clock, so the
    page measures the prices' age against Render's time, not the phone's."""
    return {"state": state, "server_time": now or _now()}


def _jsonable(value):
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    raise TypeError(type(value).__name__)


def _event(state: Optional[dict]) -> str:
    return "data: " + json.dumps(message(state), default=_jsonable, separators=(",", ":")) + "\n\n"


async def stream_events(store: LiveStore, is_disconnected: Callable[[], Awaitable[bool]],
                        keepalive_s: float) -> AsyncIterator[str]:
    """Server-Sent Events: the current state at once, then each new state as it arrives, and a
    comment line after `keepalive_s` seconds with nothing new, which keeps the connection open
    through proxies. Ends when the page has gone."""
    state, version = store.latest()
    yield "retry: 2000\n" + _event(state)
    while True:
        changed = await store.wait_newer(version, keepalive_s)
        if await is_disconnected():
            return
        if changed:
            state, version = store.latest()
            yield _event(state)
        else:
            yield ": keep-alive\n\n"
