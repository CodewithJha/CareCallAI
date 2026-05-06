"""Redis-backed session state with TTL (PRD: 30 minutes)."""

import json
from typing import Any

import redis.asyncio as redis

SESSION_TTL_SEC = 30 * 60


class SessionStore:
    """Stores short-lived conversation state keyed by Twilio ``call_sid``."""

    def __init__(self, redis_url: str):
        self._redis_url = redis_url
        self._r: redis.Redis | None = None

    async def connect(self) -> None:
        if self._r is None:
            self._r = redis.from_url(self._redis_url, decode_responses=True)

    async def close(self) -> None:
        if self._r:
            await self._r.aclose()
            self._r = None

    def _key(self, call_sid: str) -> str:
        return f"sess:{call_sid}"

    async def get_json(self, call_sid: str) -> dict[str, Any]:
        await self.connect()
        assert self._r is not None
        raw = await self._r.get(self._key(call_sid))
        if not raw:
            return {}
        return json.loads(raw)

    async def set_json(self, call_sid: str, data: dict[str, Any]) -> None:
        await self.connect()
        assert self._r is not None
        await self._r.set(self._key(call_sid), json.dumps(data), ex=SESSION_TTL_SEC)

    async def merge(self, call_sid: str, patch: dict[str, Any]) -> dict[str, Any]:
        cur = await self.get_json(call_sid)
        cur.update(patch)
        await self.set_json(call_sid, cur)
        return cur
