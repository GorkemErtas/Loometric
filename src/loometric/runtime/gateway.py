"""Same-process portfolio gateway: exact origin, server-owned auth and bounded public usage."""

import math
import os
from dataclasses import dataclass
from pathlib import Path
from secrets import token_urlsafe
from time import monotonic
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import SecretStr
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, JSONResponse
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from loometric.api.app import create_app
from loometric.api.errors import ApiError
from loometric.api.security import error_response
from loometric.api.settings import Settings
from loometric.runtime.compatibility import verify_inventory

ROOT = Path(__file__).resolve().parents[3]
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Strict-Transport-Security": "max-age=31536000",
}


@dataclass
class Bucket:
    """One process-wide bucket, constant memory; forwarded addresses cannot reset it."""

    capacity: int
    tokens: float = -1
    updated: float = 0

    def retry_after(self, now: float) -> int:
        if self.tokens < 0:
            self.tokens = float(self.capacity)
            self.updated = now
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.capacity / 60)
        self.updated = now
        if self.tokens < 1:
            return max(1, math.ceil((1 - self.tokens) * 60 / self.capacity))
        self.tokens -= 1
        return 0


def configured_rate(name: str, default: int, ceiling: int) -> int:
    value = int(os.environ.get(name, str(default)))
    if not 1 <= value <= ceiling:
        raise ValueError("INVALID_DEMO_RATE_CONFIGURATION")
    return value


class PortfolioGateway:
    def __init__(self, app: ASGIApp, settings: Settings, frontend: Path):
        self.app = app
        self.settings = settings
        self.host = urlsplit(settings.public_origin).netloc
        self.static = StaticFiles(directory=frontend, html=False, follow_symlink=False)
        # Runtime flag contains no credentials. Local/dev builds have no such flag.
        self.index = (
            (frontend / "index.html")
            .read_text(encoding="utf-8")
            .replace("</head>", '<meta name="loometric-demo" content="public">\n</head>')
        )
        self.reads = Bucket(configured_rate("LOOMETRIC_DEMO_READS_PER_MINUTE", 120, 240))
        self.writes = Bucket(configured_rate("LOOMETRIC_DEMO_WRITES_PER_MINUTE", 12, 30))
        self.predictions = Bucket(configured_rate("LOOMETRIC_DEMO_PREDICTIONS_PER_MINUTE", 6, 12))
        self.static_requests = Bucket(240)

    def guard(self, scope: Scope) -> None:
        headers = Headers(scope=scope)
        if headers.getlist("host") != [self.host]:
            raise ApiError(403, "HOST_REJECTED", "The configured portfolio host is required.")
        origins = headers.getlist("origin")
        if origins and origins != [self.settings.public_origin]:
            raise ApiError(403, "ORIGIN_REJECTED", "Same-origin portfolio access is required.")
        fetch_sites = headers.getlist("sec-fetch-site")
        # A link may open the public HTML document from another site. This exception
        # cannot authorize API calls, subresources, frames or state-changing methods.
        public_navigation = (
            scope["path"] == "/"
            and scope["method"] in ("GET", "HEAD")
            and headers.getlist("sec-fetch-mode") == ["navigate"]
            and headers.getlist("sec-fetch-dest") == ["document"]
            and fetch_sites in (["same-site"], ["cross-site"])
        )
        if fetch_sites not in ([], ["same-origin"], ["none"]) and not public_navigation:
            raise ApiError(403, "ORIGIN_REJECTED", "Same-origin portfolio access is required.")
        if scope["method"] not in ("GET", "HEAD", "POST", "DELETE"):
            raise ApiError(405, "HTTP_ERROR", "Unsupported portfolio method.")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def secured_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = dict(message.get("headers", []))
                if scope["path"].startswith("/assets/") and message["status"] == 200:
                    headers[b"cache-control"] = b"public, max-age=31536000, immutable"
                headers.update(
                    {k.lower().encode(): v.encode() for k, v in SECURITY_HEADERS.items()}
                )
                headers.pop(b"access-control-allow-origin", None)
                message["headers"] = list(headers.items())
            await send(message)

        path = scope["path"]
        headers = Headers(scope=scope)
        # Railway's deployment probe has a special Host. It cannot reach any other path.
        if path == "/healthz" and scope["method"] in ("GET", "HEAD"):
            if headers.getlist("host") in (
                [self.host],
                ["healthcheck.railway.app"],
                [f"127.0.0.1:{self.settings.port}"],
            ):
                await JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})(
                    scope, receive, secured_send
                )
                return
        try:
            self.guard(scope)
            api = path.startswith("/api/") or path == "/api"
            now = monotonic()
            bucket = (
                (self.reads if scope["method"] in ("GET", "HEAD") else self.writes)
                if api
                else self.static_requests
            )
            retry = bucket.retry_after(now)
            if not retry and path.startswith("/api/v1/predictions/"):
                retry = self.predictions.retry_after(now)
            if retry:
                response = error_response(
                    ApiError(429, "DEMO_RATE_LIMITED", "Portfolio budget exhausted; retry later."),
                    str(uuid4()),
                )
                response.headers["Retry-After"] = str(retry)
                await response(scope, receive, secured_send)
                return
            if api:
                # An in-process proxy. Client auth/cookies/forwarded headers never establish trust.
                sanitized = [
                    (k, v)
                    for k, v in scope["headers"]
                    if k.lower()
                    not in {
                        b"authorization",
                        b"cookie",
                        b"forwarded",
                    }
                    and not k.lower().startswith(b"x-forwarded-")
                ]
                sanitized.append(
                    (
                        b"authorization",
                        ("Bearer " + self.settings.token.get_secret_value()).encode(),
                    )
                )
                await self.app(
                    {**scope, "client": ("127.0.0.1", 0), "headers": sanitized},
                    receive,
                    secured_send,
                )
            elif scope["method"] not in ("GET", "HEAD"):
                raise ApiError(405, "HTTP_ERROR", "Static files are read-only.")
            elif path == "/":
                await HTMLResponse(self.index, headers={"Cache-Control": "no-store"})(
                    scope, receive, secured_send
                )
            elif path.startswith("/assets/"):
                await self.static(scope, receive, secured_send)
            else:
                raise ApiError(
                    404, "HTTP_ERROR", "The requested portfolio resource is unavailable."
                )
        except ApiError as exc:
            await error_response(exc, str(uuid4()))(scope, receive, secured_send)
        except HTTPException as exc:
            await error_response(
                ApiError(exc.status_code, "HTTP_ERROR", "The resource is unavailable."),
                str(uuid4()),
            )(scope, receive, secured_send)


def create_gateway(frontend: Path | None = None) -> PortfolioGateway:
    verify_inventory(ROOT)  # Fail startup if any of the five bundled models is missing/modified.
    settings = Settings(
        token=SecretStr(os.environ.get("LOOMETRIC_API_TOKEN") or token_urlsafe(32)),
        public_origin=os.environ.get("LOOMETRIC_PUBLIC_ORIGIN"),
        port=int(os.environ.get("PORT", "8000")),
        cors_origins=(),
    )
    if settings.public_origin is None:
        raise ValueError("EXPLICIT_HTTPS_PUBLIC_ORIGIN_REQUIRED")
    return PortfolioGateway(create_app(settings), settings, frontend or ROOT / "frontend/dist")
