"""Transport-level hardening shared by every HTTP response.

The three middlewares here are deliberately plain ASGI classes rather than
``BaseHTTPMiddleware`` subclasses: they only touch the response *start* message,
so they must not buffer the body, and they must stay out of the way of the
background task that runs the analysis pipeline after the response was sent.

Each one owns exactly one cross-cutting concern:

* :class:`RequestIdMiddleware` gives every request a correlation id, publishes
  it to the logging context and echoes it back. A client supplied id is only
  reused when it is short and strictly alphanumeric — an unvalidated header
  would let a caller forge or wrap log lines.
* :class:`TimingMiddleware` measures the request and logs the metadata that
  ``docs/privacy.md`` §4 allows (endpoint, status, duration) and nothing else.
* :class:`SecurityHeadersMiddleware` applies the header policy. The API answers
  with ``default-src 'none'`` because a JSON endpoint never needs to load
  anything; the Swagger/ReDoc pages get a narrower exception because they pull
  their bundle from a CDN, and silently breaking the documentation would be a
  worse outcome than one scoped ``script-src``.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterable, Mapping

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger, new_request_id, set_request_id

logger = get_logger(__name__)

__all__ = [
    "API_CONTENT_SECURITY_POLICY",
    "DOCUMENTATION_CONTENT_SECURITY_POLICY",
    "PROCESS_TIME_HEADER",
    "REQUEST_ID_HEADER",
    "SECURITY_HEADERS",
    "RequestIdMiddleware",
    "SecurityHeadersMiddleware",
    "TimingMiddleware",
]

#: Correlation id header, both accepted on the way in and set on the way out.
REQUEST_ID_HEADER = "x-request-id"
#: Server-side duration of the request, in milliseconds.
PROCESS_TIME_HEADER = "x-process-time-ms"

#: A caller-provided correlation id is echoed only in this exact shape.
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

#: Headers added to every response unless the handler set them itself.
SECURITY_HEADERS: Mapping[str, str] = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "permissions-policy": (
        "accelerometer=(), autoplay=(), camera=(), display-capture=(), "
        "encrypted-media=(), geolocation=(), gyroscope=(), magnetometer=(), "
        "microphone=(), midi=(), payment=(), usb=(), xr-spatial-tracking=()"
    ),
    # Analysis results and reports are personal by nature: no intermediary may
    # keep a copy once the response was delivered.
    "cache-control": "no-store",
}

#: JSON and PDF responses never legitimately load a sub-resource.
API_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)

#: Swagger UI and ReDoc are served from a CDN bundle; nothing else is allowed.
DOCUMENTATION_CONTENT_SECURITY_POLICY = (
    "default-src 'none'; script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
    "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
    "font-src 'self' https://cdn.jsdelivr.net; "
    "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.redoc.ly; "
    "worker-src 'self' blob:; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)


class RequestIdMiddleware:
    """Bind a correlation id to the request context and to the response."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope) or new_request_id()
        set_request_id(request_id)

        async def send_with_request_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        await self.app(scope, receive, send_with_request_id)


class TimingMiddleware:
    """Measure the request and log the outcome as metadata only."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status_code = 500

        async def send_with_timing(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                elapsed_ms = (time.perf_counter() - started) * 1000
                MutableHeaders(scope=message)[PROCESS_TIME_HEADER] = f"{elapsed_ms:.1f}"
            await send(message)

        try:
            await self.app(scope, receive, send_with_timing)
        finally:
            # The query string is dropped on purpose: only the routed path is
            # metadata, a query string could carry whatever a caller put there.
            logger.info(
                "http_request",
                extra={
                    "method": str(scope.get("method", "-")),
                    "path": str(scope.get("path", "-")),
                    "status_code": status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                },
            )


class SecurityHeadersMiddleware:
    """Apply the header policy, with a narrower CSP for the docs pages."""

    def __init__(self, app: ASGIApp, *, documentation_paths: Iterable[str] = ()) -> None:
        self.app = app
        self._documentation_paths = frozenset(documentation_paths)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = str(scope.get("path", ""))
        policy = (
            DOCUMENTATION_CONTENT_SECURITY_POLICY
            if path in self._documentation_paths
            else API_CONTENT_SECURITY_POLICY
        )

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    if name not in headers:
                        headers[name] = value
                if "content-security-policy" not in headers:
                    headers["content-security-policy"] = policy
            await send(message)

        await self.app(scope, receive, send_with_headers)


def _incoming_request_id(scope: Scope) -> str | None:
    """Return the caller's correlation id when it is safe to reuse verbatim."""
    candidate = Headers(scope=scope).get(REQUEST_ID_HEADER)
    if candidate is None or not _SAFE_REQUEST_ID.match(candidate):
        return None
    return candidate
