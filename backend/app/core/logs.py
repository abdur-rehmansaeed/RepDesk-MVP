"""Structured logs: one JSON object per line, with no names, phones or secrets."""

import json
import logging
import time
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

STANDARD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "color_message"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        entry |= {k: v for k, v in vars(record).items() if k not in STANDARD}
        if record.exc_info:
            error = record.exc_info[1]
            if isinstance(error, DBAPIError):
                # The full text can hold what someone typed, or a person's row.
                entry["error"] = f"database error {getattr(error.orig, 'sqlstate', None)}"
            else:
                entry["error"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def setup() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    # These write full addresses, which can hold a phone number or a webhook's verify token.
    logging.getLogger("uvicorn.access").disabled = True
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("httpcore2").setLevel(logging.WARNING)


def install(app: FastAPI) -> None:
    logger = logging.getLogger("app.requests")

    @app.middleware("http")
    async def log_request(request: Request, call_next):
        start, request_id = time.perf_counter(), uuid4().hex[:12]
        failed = None
        try:
            response = await call_next(request)
        except Exception as error:
            failed = error
            response = JSONResponse({"message": "Something went wrong. Please try again."}, 500)
        route = request.scope.get("route")
        logger.log(
            logging.ERROR if failed else logging.INFO,
            "request",
            exc_info=failed,
            extra={
                "request_id": request_id,
                "method": request.method,
                "route": getattr(route, "path", "unknown"),
                "status": response.status_code,
                "ms": round((time.perf_counter() - start) * 1000),
            },
        )
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
