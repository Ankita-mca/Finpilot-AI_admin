"""Request ID middleware and contextvar helper for end-to-end request tracing."""

from __future__ import annotations

import contextvars
import re
import uuid

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")


def get_current_request_id() -> str:
    """Return the request ID for the active HTTP request, or '' outside a request."""
    return _request_id_var.get()


def _resolve_request_id(header_value: str) -> str:
    candidate = header_value.strip()
    if _REQUEST_ID_RE.match(candidate):
        return candidate
    return f"req-{uuid.uuid4().hex[:8]}"


class RequestIDMiddleware:
    """Attach a validated or generated request ID to each request, contextvar, and response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = _resolve_request_id(request.META.get("HTTP_X_REQUEST_ID", ""))
        request.request_id = request_id
        token = _request_id_var.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            _request_id_var.reset(token)
        response["X-Request-ID"] = request_id
        return response
