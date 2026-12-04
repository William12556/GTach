"""
Work items routes (design-7d400678 §5.2, §7.1; change-1577d969).

GET /api/items/        {items, warnings} from the work items service, and
                       stages: the manifest's stage ids in order, for the
                       screen's stage filter and sort (FR-08)
GET /api/items/{uuid}  one work item, or 404 {error}

The service runs in a thread, so the poller and other requests are not
blocked.
"""

from __future__ import annotations

import asyncio

from aiohttp import web

from manifest import ManifestError
from services import items as items_service


def register(app: web.Application, ctx) -> None:
    """Add GET / and GET /{uuid} under /api/items/."""

    async def load() -> dict:
        return await asyncio.to_thread(items_service.cached_items, ctx.project_root, ctx.hub, ctx.manifest)

    async def list_items(request: web.Request) -> web.Response:
        try:
            result = await load()
            stage_ids = [s.id for s in (await asyncio.to_thread(ctx.manifest)).stages]
        except ManifestError as e:
            return web.json_response({"error": str(e)}, status=500)
        return web.json_response({"items": result["items"], "warnings": result["warnings"],
                                  "stages": stage_ids})

    async def one_item(request: web.Request) -> web.Response:
        uuid = request.match_info["uuid"]
        try:
            result = await load()
        except ManifestError as e:
            return web.json_response({"error": str(e)}, status=500)
        found = items_service.find(result, uuid)
        if found is None:
            return web.json_response({"error": f"work item {uuid}: not found"}, status=404)
        return web.json_response(found)

    app.router.add_get("/", list_items)
    app.router.add_get("/{uuid}", one_item)
