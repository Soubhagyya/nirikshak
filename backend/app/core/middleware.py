"""Pure-ASGI sliding-window rate limiter & security headers middleware.

NOTE: For multi-worker production deployments behind a load balancer, replace
the in-memory store with Redis-backed rate limiting.
"""

import json
import time
from collections import defaultdict, deque
from typing import Deque, Dict

from app.core.config import settings


class RateLimitAndSecurityMiddleware:
    def __init__(self, app):
        self.app = app
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    def _is_limited(self, bucket: str, limit: int, window_seconds: int = 60) -> bool:
        now = time.monotonic()
        dq = self._hits[bucket]
        while dq and now - dq[0] > window_seconds:
            dq.popleft()
        if len(dq) >= limit:
            return True
        dq.append(now)
        return False

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        client = scope.get("client")
        client_ip = client[0] if client else "unknown"

        if path.startswith("/api/auth/login") and self._is_limited(
            f"login:{client_ip}", settings.RATE_LIMIT_LOGIN_PER_MINUTE
        ):
            body = json.dumps({"detail": "Too many login attempts. Please wait a minute and retry."}).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 429,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode("ascii"))],
            })
            await send({"type": "http.response.body", "body": body})
            return

        if path.startswith("/api/") and self._is_limited(
            f"api:{client_ip}", settings.RATE_LIMIT_API_PER_MINUTE
        ):
            body = json.dumps({"detail": "Rate limit exceeded. Please slow down."}).encode("utf-8")
            await send({
                "type": "http.response.start",
                "status": 429,
                "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode("ascii"))],
            })
            await send({"type": "http.response.body", "body": body})
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-content-type-options", b"nosniff"))
                headers.append((b"x-frame-options", b"DENY"))
                headers.append((b"referrer-policy", b"strict-origin-when-cross-origin"))
                if path.startswith("/api/auth"):
                    headers.append((b"cache-control", b"no-store"))
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)
