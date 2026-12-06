import hmac
import logging
import time
import uuid
from collections import defaultdict, deque

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.config import get_settings

logger = logging.getLogger("mdi.requests")


class SecurityMiddleware:
    def __init__(self, app):
        self.app = app
        self.requests = defaultdict(deque)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request = Request(scope, receive=receive)
        settings = get_settings()
        path = request.url.path
        request_id = uuid.uuid4().hex
        started = time.monotonic()

        if path.startswith(settings.api_v1_prefix):
            expected = settings.api_access_token
            if expected:
                supplied = request.headers.get("authorization", "")
                token = supplied[7:] if supplied.lower().startswith("bearer ") else ""
                if not token or not hmac.compare_digest(token.encode(), expected.encode()):
                    response = JSONResponse({"detail": "A valid bearer token is required"}, status_code=401,
                                            headers={"WWW-Authenticate": "Bearer", "X-Request-ID": request_id})
                    await response(scope, receive, send)
                    return
            elif settings.app_env.lower() == "production":
                response = JSONResponse({"detail": "API authentication is not configured"}, status_code=503,
                                        headers={"X-Request-ID": request_id})
                await response(scope, receive, send)
                return

            if path == settings.api_v1_prefix + "/documents" and request.method == "POST":
                content_length = request.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > settings.max_upload_bytes + 1024 * 1024:
                    response = JSONResponse({"detail": "Request exceeds the upload size limit"}, status_code=413,
                                            headers={"X-Request-ID": request_id})
                    await response(scope, receive, send)
                    return

            now = time.monotonic()
            key = (request.client.host if request.client else "unknown",
                   "upload" if path == settings.api_v1_prefix + "/documents" and request.method == "POST" else "api")
            window = self.requests[key]
            while window and now - window[0] >= 60:
                window.popleft()
            limit = settings.upload_rate_limit_per_minute if key[1] == "upload" else settings.rate_limit_per_minute
            if len(window) >= limit:
                response = JSONResponse({"detail": "Rate limit exceeded. Retry in a minute."}, status_code=429,
                                        headers={"Retry-After": "60", "X-Request-ID": request_id})
                await response(scope, receive, send)
                return
            window.append(now)

            if len(self.requests) > 10000:
                self.requests = defaultdict(deque, {k: v for k, v in self.requests.items() if v and now - v[-1] < 60})

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                additions = [
                    (b"x-request-id", request_id.encode()),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"cross-origin-resource-policy", b"same-site"),
                ]
                if settings.app_env.lower() == "production":
                    additions.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
                existing = {key.lower() for key, _ in headers}
                headers.extend((key, value) for key, value in additions if key not in existing)
                message["headers"] = headers
                logger.info("request_complete", extra={
                    "request_id": request_id, "method": request.method, "path": path,
                    "status_code": message["status"], "duration_ms": round((time.monotonic() - started) * 1000, 2),
                })
            await send(message)

        await self.app(scope, receive, send_with_headers)
