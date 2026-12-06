#!/usr/bin/env python3
"""
AI-G&O web GUI server (design-7d400678 §3.0 to §6.0; change-12dc7ae4).

One asyncio process per project (CON-02, design §3.2). The project root is
three levels above this file (<root>/ai/webui/src/server.py). The server
binds 127.0.0.1 only (CON-04), creates a session token held only in memory,
prints the address with the token and opens it in the browser.

Routes:
    GET /                       the shell page with the token in a meta tag
    GET /static/<file>          files of ai/webui/static/
    GET /plugins/<id>/<file>    .js and .css files of a plugin folder
    GET /api/shell              project, governance model, address, screens
    GET /api/events             Server-Sent Events (events.py)
    /api/chat/...               planner chat (change-e534ddb0; chat/, _add_chat_routes)
    /api/<id>/...               plugin routes (plugins.py)

Every request passes the security middleware (security.py, design §6.0).

Start: ai/webui/start [--no-browser]
"""

from __future__ import annotations

import argparse
import asyncio
import html
import os
import secrets
import socket
import sys
import webbrowser
from pathlib import Path
from typing import Callable

SRC_DIR = Path(os.path.abspath(__file__)).parent
# CON-02: <root>/ai/webui/src/server.py; symlinks are not resolved, so a
# project that links ai/webui/ in is served as itself.
PROJECT_ROOT = SRC_DIR.parents[2]
STATIC_DIR = SRC_DIR.parent / "static"
PLUGINS_DIR = SRC_DIR / "plugins"
CORE_SRC = SRC_DIR.parents[1] / "core" / "src"

for _p in (str(SRC_DIR), str(CORE_SRC)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:  # FR-08: a clear message when the interpreter lacks aiohttp
    from aiohttp import web
except ImportError:
    web = None  # type: ignore[assignment]

import yaml  # noqa: E402

import paths  # noqa: E402
from manifest import ManifestError, load_manifest, locate_manifest  # noqa: E402

if web is not None:
    import events  # noqa: E402
    import plugins as plugin_loader  # noqa: E402
    import security  # noqa: E402
    from chat.profiles import default_profile  # noqa: E402  change-e534ddb0
    from chat.runner import ChatService, RequestError  # noqa: E402  change-e534ddb0

HOST = "127.0.0.1"  # CON-04, design §6.0: never 0.0.0.0
DEFAULT_PORT = 8731
PORT_ATTEMPTS = 20
TOKEN_PLACEHOLDER = "__AIGO_TOKEN__"
CONTENT_TYPES = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".css": "text/css",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}

if web is not None:
    HUB_KEY = web.AppKey("hub", events.EventHub)
    PLUGINS_KEY = web.AppKey("plugins", list)
    CHAT_KEY = web.AppKey("chat", ChatService)  # change-e534ddb0


class StartError(Exception):
    """A reason the server refuses to start; the message is one line."""


# --- start checks (FR-02) ---

def check_project(root: Path) -> None:
    """Refuse a folder that is not a downstream project or has no governance model."""
    if not (root / "ai" / "workspace").is_dir():
        raise StartError(f"not a downstream project (CON-03): no {root / 'ai' / 'workspace'}/ directory")
    try:
        load_manifest(locate_manifest(str(root / "ai" / "governance")))
    except ManifestError as e:
        raise StartError(str(e)) from e


def read_port(root: Path) -> int:
    """webui.port from ai/config.yaml, default 8731; a missing file means defaults."""
    config = root / "ai" / "config.yaml"
    prefix = "configuration error (ai/config.yaml)"
    if not config.is_file():
        return DEFAULT_PORT
    try:
        data = yaml.safe_load(config.read_text()) or {}
    except (OSError, yaml.YAMLError) as e:
        first = (str(e).splitlines() or [type(e).__name__])[0]
        raise StartError(f"{prefix}: cannot be read: {first}") from e
    if not isinstance(data, dict):
        raise StartError(f"{prefix}: must be a mapping")
    webui = data.get("webui")
    if webui is None:
        return DEFAULT_PORT
    if not isinstance(webui, dict):
        raise StartError(f"{prefix}: webui: must be a mapping")
    port = webui.get("port", DEFAULT_PORT)
    if not isinstance(port, int) or isinstance(port, bool) or not 1024 <= port <= 65535:
        raise StartError(f"{prefix}: webui.port: must be an integer from 1024 to 65535, got {port!r}")
    return port


# --- port (FR-03) ---

def port_free(port: int) -> bool:
    """True when HOST:port can be bound now."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # as aiohttp binds
        try:
            s.bind((HOST, port))
        except OSError:
            return False
    return True


def choose_port(start: int, probe: Callable[[int], bool] = port_free,
                attempts: int = PORT_ATTEMPTS) -> int:
    """webui.port, or the next free port above it (up to `attempts` ports)."""
    last = min(start + attempts - 1, 65535)
    for port in range(start, last + 1):
        if probe(port):
            return port
    raise StartError(f"no free port from {start} to {last} on {HOST}")


# --- application (FR-03) ---

def _content_type(path: Path) -> str:
    return CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")


def _file_response(path: Path) -> "web.Response":
    ctype = _content_type(path)
    charset = "utf-8" if ctype.startswith("text/") or ctype == "application/json" else None
    return web.Response(body=path.read_bytes(), content_type=ctype, charset=charset)


def create_app(project_root: Path, token: str, port: int, *,
               plugins_dir: Path | None = None) -> "web.Application":
    """Build the application; raises PluginError for an invalid plugin."""
    root = Path(project_root)
    loaded = plugin_loader.load_plugins(plugins_dir if plugins_dir is not None else PLUGINS_DIR)
    by_id = {p.id: p for p in loaded}
    address = f"http://{HOST}:{port}/"

    hub = events.EventHub({
        "workspace": root / "ai" / "workspace",
        "tasks": root / "ai" / "task.md",
        "engine": paths.state_dir(root),
        "config": root / "ai" / "config.yaml",
        "chat": root / "ai" / "chat",
    }, resolvers={"engine": lambda: paths.state_dir(root)})  # change-1577d969: re-resolved on config
    app = web.Application(middlewares=[security.make_middleware(token, port)])
    app.on_response_prepare.append(security.add_security_headers)
    app[HUB_KEY] = hub
    app[PLUGINS_KEY] = loaded
    events.install(app, hub)

    async def index(request: web.Request) -> web.Response:
        page = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
        page = page.replace(TOKEN_PLACEHOLDER, html.escape(token, quote=True))
        return web.Response(text=page, content_type="text/html", charset="utf-8")

    async def static(request: web.Request) -> web.Response:
        name = request.match_info["name"]
        for entry in STATIC_DIR.iterdir():
            if entry.name == name and entry.is_file() and not name.startswith("."):
                return _file_response(entry)
        raise web.HTTPNotFound()

    async def plugin_static(request: web.Request) -> web.Response:
        plugin = by_id.get(request.match_info["id"])
        path = plugin.static_file(request.match_info["name"]) if plugin else None
        if path is None:
            raise web.HTTPNotFound()
        return _file_response(path)

    async def shell(request: web.Request) -> web.Response:
        try:
            manifest = load_manifest(locate_manifest(str(root / "ai" / "governance")))
        except ManifestError as e:
            return web.json_response({"error": str(e)}, status=500)
        return web.json_response({
            "project": root.name,
            "model": {"name": manifest.name, "version": manifest.version},
            "address": address,
            "screens": [{"id": p.id, "label": p.label, "order": p.order,
                         "screen": f"/plugins/{p.id}/{p.screen}"} for p in loaded],
        })

    app.router.add_get("/", index)
    app.router.add_get("/static/{name}", static)
    app.router.add_get("/plugins/{id}/{name}", plugin_static)
    app.router.add_get("/api/shell", shell)
    app.router.add_get("/api/events", hub.handle)

    _add_chat_routes(app, ChatService(root, hub.publish, hub))  # change-e534ddb0

    ctx = plugin_loader.PluginContext(root, hub.publish, hub)  # change-1577d969: hub for FR-05
    for plugin in loaded:
        if plugin.register is None:
            continue
        sub = web.Application()
        try:
            plugin.register(sub, ctx)
        except Exception as e:
            raise plugin_loader.PluginError(
                f"plugin {plugin.folder}: routes: register failed: {type(e).__name__}: {e}") from e
        app.add_subapp(f"/api/{plugin.id}/", sub)
    return app


# --- planner chat (change-e534ddb0; design §5.2, §8.0) ---

def _error(message: str, status: int, field: str | None = None) -> "web.Response":
    """design §5.1: {error, field?} with a 4xx or 5xx status."""
    body = {"error": message}
    if field:
        body["field"] = field
    return web.json_response(body, status=status)


def _add_chat_routes(app: "web.Application", chat: "ChatService") -> None:
    """
    The chat is part of the shell, not a screen plugin (change-e534ddb0, FR-09):

        GET  /api/chat/sessions[?q=]             entries, newest first
        POST /api/chat/sessions                  {kind: item, uuid} or {kind: new}
        GET  /api/chat/sessions/{id}             session, events, warnings, status, reply
        POST /api/chat/sessions/{id}/messages    {content, model?, profile?} -> 202 {reply}
        GET  /api/chat/models                    providers and their models, planner, notice
        GET  /api/chat/profiles                  profiles, default, error
        GET  /api/chat/context?session=&model=   {estimate, window}

    Services run in threads or as tasks, so the poller is not blocked; the
    route handlers read the service from app[CHAT_KEY].
    """
    app[CHAT_KEY] = chat

    async def cleanup(_app: "web.Application") -> None:
        await _app[CHAT_KEY].close()

    app.on_cleanup.append(cleanup)

    def service(request: web.Request) -> "ChatService":
        return request.app[CHAT_KEY]

    async def guarded(fn):
        try:
            return await fn()
        except RequestError as e:
            return _error(e.message, e.status, e.field)
        except ManifestError as e:
            return _error(str(e), 500)

    async def json_body(request: web.Request) -> dict:
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            raise RequestError(400, "the request body must be a JSON object") from None
        if not isinstance(body, dict):
            raise RequestError(400, "the request body must be a JSON object")
        return body

    async def list_sessions(request: web.Request) -> web.Response:
        async def go():
            entries = await asyncio.to_thread(service(request).list_sessions, request.query.get("q"))
            return web.json_response({"sessions": entries})
        return await guarded(go)

    async def create_session(request: web.Request) -> web.Response:
        async def go():
            body = await json_body(request)
            chat_ = service(request)
            if body.get("kind") == "item":
                entry, created = await asyncio.to_thread(chat_.open_item, body.get("uuid"))
            elif body.get("kind") == "new":
                entry, created = await asyncio.to_thread(chat_.open_new)
            else:
                raise RequestError(400, "kind: must be 'item' or 'new'", "kind")
            return web.json_response({"session": entry, "created": created},
                                     status=201 if created else 200)
        return await guarded(go)

    async def one_session(request: web.Request) -> web.Response:
        async def go():
            session_id = request.match_info["id"]
            view = await asyncio.to_thread(service(request).view, session_id)
            if view is None:
                raise RequestError(404, f"session {session_id}: not found")
            return web.json_response(view)
        return await guarded(go)

    async def post_message(request: web.Request) -> web.Response:
        async def go():
            body = await json_body(request)
            reply = await service(request).start(request.match_info["id"], body.get("content"),
                                                 body.get("model"), body.get("profile"))
            return web.json_response({"reply": reply}, status=202)
        return await guarded(go)

    async def models(request: web.Request) -> web.Response:
        async def go():
            return web.json_response(await service(request).models())
        return await guarded(go)

    async def profiles_(request: web.Request) -> web.Response:
        async def go():
            available, error = await asyncio.to_thread(service(request).profiles)
            return web.json_response({"profiles": [p.as_dict() for p in available],
                                      "default": default_profile(available).name, "error": error})
        return await guarded(go)

    async def context_use(request: web.Request) -> web.Response:
        async def go():
            session_id = request.query.get("session", "")
            return web.json_response(await service(request).context_use(
                session_id, request.query.get("model") or None))
        return await guarded(go)

    app.router.add_get("/api/chat/sessions", list_sessions)
    app.router.add_post("/api/chat/sessions", create_session)
    app.router.add_get("/api/chat/sessions/{id}", one_session)
    app.router.add_post("/api/chat/sessions/{id}/messages", post_message)
    app.router.add_get("/api/chat/models", models)
    app.router.add_get("/api/chat/profiles", profiles_)
    app.router.add_get("/api/chat/context", context_use)


# --- main (FR-02, FR-03, FR-08) ---

def _serve(app: "web.Application", port: int) -> None:
    """Run until Ctrl-C."""
    web.run_app(app, host=HOST, port=port, print=None)


def main(argv: list[str] | None = None, *,
         port_probe: Callable[[int], bool] | None = None) -> int:
    if web is None:
        print(f"aiohttp is not installed for {sys.executable}; install ai/webui/requirements.txt",
              file=sys.stderr)
        return 1
    parser = argparse.ArgumentParser(prog="ai/webui/start", description="AI-G&O web GUI")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    args = parser.parse_args(argv)

    root = PROJECT_ROOT
    try:
        check_project(root)
        port = choose_port(read_port(root), port_probe or port_free)
        token = secrets.token_urlsafe(32)  # design §6.0: in memory only, never written
        app = create_app(root, token, port)
    except (StartError, plugin_loader.PluginError) as e:
        print(str(e), file=sys.stderr)
        return 1

    url = f"http://{HOST}:{port}/?t={token}"
    print(f"AI-G&O web GUI: {url}")
    print("Stop with Ctrl-C", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        _serve(app, port)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
