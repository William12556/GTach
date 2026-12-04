"""
Request security of the web GUI server (design-7d400678 §6.0 v1.2; change-12dc7ae4).

Threat: the GUI can write files and run commands, so any web page in the
operator's browser could try to reach it on localhost, including through DNS
rebinding (NFR-01). The middleware applies to every request, plugin routes
included, and enforces, in order:

1. Host check: Host must be exactly 127.0.0.1:<port> or localhost:<port>.
2. OPTIONS is refused with 405 (no CORS preflight is ever answered).
3. Token exchange: GET /?t=<token> sets the session cookie and redirects to /.
4. Session cookie: every other request needs the cookie holding the token.
5. Request token and Origin: every request that is not GET or HEAD also needs
   the X-AIGO-Token header and an Origin equal to the GUI's own.

The response hook adds the Content-Security-Policy and nosniff headers to
every response and strips any Access-Control-* header.
"""

from __future__ import annotations

import hmac
import logging
from typing import Awaitable, Callable

from aiohttp import web

COOKIE_NAME = "aigo_token"
TOKEN_HEADER = "X-AIGO-Token"
CSP = "default-src 'self'; frame-ancestors 'none'"
_SAFE_METHODS = ("GET", "HEAD")

log = logging.getLogger("aigo.webui")

Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]


def tokens_equal(given: str | None, token: str) -> bool:
    """Constant-time comparison; a missing value never matches."""
    if not given:
        return False
    return hmac.compare_digest(given.encode("utf-8"), token.encode("utf-8"))


def error_response(request: web.Request, status: int, message: str) -> web.Response:
    """JSON {error} for /api/ paths (design §5.1), short text elsewhere."""
    if request.path.startswith("/api/"):
        return web.json_response({"error": message}, status=status)
    return web.Response(status=status, text=message + "\n")


def make_middleware(token: str, port: int):
    """Build the security middleware for one server token and port."""
    # change-12dc7ae4, design §6.0 Host check: defeats DNS rebinding
    allowed_hosts = (f"127.0.0.1:{port}", f"localhost:{port}")

    @web.middleware
    async def security_middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        host = request.headers.get("Host", "")
        if host not in allowed_hosts:
            return error_response(request, 403, "forbidden: unexpected Host header")

        # change-12dc7ae4, design §6.0 No CORS: preflight requests are refused
        if request.method == "OPTIONS":
            return error_response(request, 405, "method not allowed")

        # change-12dc7ae4, design §6.0 Session token: exchange ?t= for a cookie
        if request.path == "/" and "t" in request.query and request.method in _SAFE_METHODS:
            if not tokens_equal(request.query.get("t"), token):
                return error_response(request, 401, "invalid token: open the address printed by the start command")
            response = web.Response(status=302, headers={"Location": "/"})
            response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="Strict", path="/")
            return response

        # change-12dc7ae4, design §6.0 v1.2: every page, static file and endpoint needs the cookie
        if not tokens_equal(request.cookies.get(COOKIE_NAME), token):
            return error_response(request, 401, "not signed in: open the address printed by the start command")

        # change-12dc7ae4, design §6.0 Request token and Origin check (v1.2: Origin required)
        if request.method not in _SAFE_METHODS:
            if not tokens_equal(request.headers.get(TOKEN_HEADER), token):
                return error_response(request, 403, f"forbidden: missing or wrong {TOKEN_HEADER} header")
            if request.headers.get("Origin") != "http://" + host:
                return error_response(request, 403, "forbidden: missing or foreign Origin header")

        try:
            return await handler(request)
        except web.HTTPException as exc:
            if exc.status >= 400:
                return error_response(request, exc.status, exc.reason)
            raise
        except Exception:  # design §5.1: errors are JSON with a 5xx status
            log.exception("unhandled error in %s %s", request.method, request.path)
            return error_response(request, 500, "internal server error")

    return security_middleware


async def add_security_headers(request: web.Request, response: web.StreamResponse) -> None:
    """on_response_prepare hook: CSP and nosniff on every response, no CORS headers."""
    # change-12dc7ae4, design §6.0 No CORS: no Access-Control-* header ever leaves
    for name in [h for h in response.headers if h.lower().startswith("access-control-")]:
        del response.headers[name]
    # change-12dc7ae4, design §6.0 v1.2: no inline script, no framing, no sniffing
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
