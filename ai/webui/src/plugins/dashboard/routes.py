"""
Dashboard routes (design-7d400678 §5.2; change-1577d969).

GET /api/dashboard/ returns the status service result (FR-08, read-only
part). The service runs in a thread, so the poller and other requests are
not blocked.
"""

from __future__ import annotations

import asyncio

from aiohttp import web

from manifest import ManifestError
from services import status


def register(app: web.Application, ctx) -> None:
    """Add GET / under /api/dashboard/."""

    async def dashboard(request: web.Request) -> web.Response:
        try:
            result = await asyncio.to_thread(status.cached_dashboard, ctx.project_root, ctx.hub, ctx.manifest)
        except ManifestError as e:
            return web.json_response({"error": str(e)}, status=500)
        return web.json_response(result)

    app.router.add_get("/", dashboard)
