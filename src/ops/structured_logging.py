"""Bounded per-process audit trail. Never serialize user-supplied strings."""

import json
import logging
import math
import sqlite3
import time
import uuid
from collections import deque
from threading import Lock

from fastapi import HTTPException
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


def _safe_server_error(record):
    if record.exc_info or record.exc_text:
        record.msg = "Server exception (details suppressed)"
        record.args = ()
        record.exc_info = record.exc_text = record.stack_info = None
    return True


def _drop_request(record):
    return False


def _safe_httpx(record):
    # httpx reports full URLs at INFO, including TestClient and provider traffic.
    return not str(record.msg).startswith("HTTP Request:")


def configure_logging():
    # Also cover direct uvicorn invocations without the Docker entrypoint.
    logging.getLogger("uvicorn.access").addFilter(_drop_request)
    logging.getLogger("uvicorn.error").addFilter(_safe_server_error)
    logging.getLogger("httpx").addFilter(_safe_httpx)
    logging.getLogger("httpx2").addFilter(_safe_httpx)
    logger.setLevel(logging.INFO)
    if not logger.hasHandlers():
        logger.addHandler(logging.StreamHandler())


_events = deque(maxlen=512)
_lock = Lock()
MAX_BYTES = 12_100_000  # allow a full 2M-character CSV with JSON escaping


def recent():
    with _lock:
        return [entry.copy() for entry in _events]


def counts():
    rows = recent()
    return {
        "requests": len(rows),
        "errors": sum(r["status_code"] >= 400 or r["interrupted"] for r in rows),
        "degraded": sum(r["degraded_mode"] for r in rows),
        "capacity": _events.maxlen,
    }


async def validation_error(request, exc):
    """Keep the standard 422 shape without reflecting payloads or validator context."""
    detail = []
    dep = getattr(request.scope.get("route"), "dependant", None)
    fields = {}
    for source in ("body", "path", "query", "header", "cookie"):
        params = getattr(dep, source + "_params", ())
        names = {field.alias for field in params}
        if source == "body":
            for field in params:
                names.update(getattr(field.field_info.annotation, "model_fields", {}))
        fields[source] = names
    for error in exc.errors()[:32]:
        source, *parts = error["loc"]
        location = [source if source in fields else "request"]
        for index, part in enumerate(parts):
            known = index == 0 and part in fields.get(source, ())
            location.append(part if known or isinstance(part, int) else "[redacted]")
        detail.append({"loc": location, "type": error["type"], "msg": "Invalid value"})
    return JSONResponse({"detail": detail}, status_code=422)


def _number(raw):
    if not math.isfinite(float(raw)):
        raise ValueError("Non-finite number")


class AuditMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        start = time.perf_counter()
        state = scope.setdefault("state", {})
        state["request_id"] = uuid.uuid4().hex
        status = None
        interrupted = False
        body = bytearray()

        async def bounded_receive():
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > MAX_BYTES:
                    raise HTTPException(422, "Request body too large")
                body.extend(chunk)
                if body and not message.get("more_body"):
                    try:
                        json.loads(body, parse_float=_number, parse_constant=_number)
                    except (ValueError, RecursionError) as exc:
                        raise HTTPException(422, "Invalid JSON body") from exc
                    body.clear()
            return message

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message["headers"].append((b"x-request-id", state["request_id"].encode()))
            await send(message)

        try:
            await self.app(scope, bounded_receive, respond)
        except Exception as exc:  # noqa: BLE001 - ASGI confidentiality boundary
            if status is not None:
                # Never send a second status or falsely complete a truncated response.
                # Uvicorn closes an incomplete ASGI response when the callable returns.
                interrupted = True
                return
            unavailable = isinstance(exc, (sqlite3.Error, OSError, json.JSONDecodeError))
            detail = (
                "Local dependency unavailable."
                if unavailable
                else "Unexpected internal server error."
            )
            response = JSONResponse(
                {"detail": detail, "request_id": state["request_id"]},
                status_code=503 if unavailable else 500,
            )
            await response(scope, receive, respond)
        finally:
            method = scope["method"]
            status = status or 500
            entry = {
                "request_id": state["request_id"],
                "route": getattr(scope.get("route"), "path", "unmatched"),
                "method": method
                if method in {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}
                else "OTHER",
                "status_code": status,
                "latency_ms": round((time.perf_counter() - start) * 1000, 3),
                "interrupted": interrupted,
                "degraded_mode": interrupted or status >= 500 or bool(state.get("degraded")),
                "error_code": "RESPONSE_INTERRUPTED"
                if interrupted
                else f"HTTP_{status}"
                if status >= 400
                else state.get("error_code"),
            }
            with _lock:
                _events.append(entry)
            logger.info(json.dumps(entry, separators=(",", ":")))
