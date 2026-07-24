"""
Redis-backed rate limiting middleware.
Uses a fixed-window algorithm with per-IP (anonymous) and per-user (authenticated) limits.
"""

import time

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse

from app.core.config import settings
from app.core.redis import redis_pool
from app.core.security import decode_access_token


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Rate limiting middleware using Redis fixed-window counters.

    - Authenticated users: RATE_LIMIT_AUTHENTICATED requests per window.
    - Anonymous users: RATE_LIMIT_ANONYMOUS requests per window.
    - Returns 429 Too Many Requests with Retry-After header on limit breach.
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        # Skip rate limiting for health check, metrics, and docs
        if request.url.path in ("/health", "/metrics", "/docs", "/redoc", "/openapi.json"):
            return await call_next(request)

        # Skip rate limiting if Redis is not available
        if redis_pool is None:
            return await call_next(request)

        limit_headers = None
        try:
            client_id, limit = await self._identify_client(request)
            window = settings.RATE_LIMIT_WINDOW_SECONDS
            window_key = int(time.time() // window)
            redis_key = f"rl:{client_id}:{window_key}"

            current_count = await redis_pool.incr(redis_key)
            if current_count == 1:
                await redis_pool.expire(redis_key, window)

            remaining = max(0, limit - current_count)
            reset_at = (window_key + 1) * window
            retry_after = max(0, reset_at - int(time.time()))

            if current_count > limit:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Rate limit exceeded. Please try again later.",
                        "retry_after": retry_after,
                    },
                    headers={
                        "Retry-After": str(retry_after),
                        "X-RateLimit-Limit": str(limit),
                        "X-RateLimit-Remaining": "0",
                        "X-RateLimit-Reset": str(reset_at),
                    },
                )

            limit_headers = {
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": str(remaining),
                "X-RateLimit-Reset": str(reset_at),
            }
        except Exception:
            # If Redis or rate limit check fails, fall back gracefully
            pass

        response = await call_next(request)
        if limit_headers:
            for k, v in limit_headers.items():
                response.headers[k] = v
        return response

    async def _identify_client(self, request: Request) -> tuple[str, int]:
        """
        Identify the client and determine their rate limit.

        Returns:
            Tuple of (client_identifier, rate_limit).
        """
        # Try to extract user from JWT token
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:]
            payload = decode_access_token(token)
            if payload and "sub" in payload:
                return f"user:{payload['sub']}", settings.RATE_LIMIT_AUTHENTICATED

        # Fall back to IP address for anonymous users
        client_ip = request.client.host if request.client else "unknown"
        return f"ip:{client_ip}", settings.RATE_LIMIT_ANONYMOUS
