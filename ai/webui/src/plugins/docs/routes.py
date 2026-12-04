"""
Documents routes (design-7d400678 §5.2, §10.1; requirements FR-05-02;
change-b82c3087).

GET /api/docs/            {documents, kinds}: every governance document of a
                          kind declared in the manifest's documents: block,
                          and the kinds in order, for the screen's filter
GET /api/docs/view?path=  the structured view of a listed document, or 404
                          {error}; a path not in the list is never read

The service runs in a thread, so the poller and other requests are not
blocked. Read-only.
"""

from __future__ import annotations

import asyncio

from aiohttp import web

from manifest import ManifestError
from services import documents as documents_service


def register(app: web.Application, ctx) -> None:
    """Add GET / and GET /view under /api/docs/ (change-b82c3087)."""

    async def list_docs(request: web.Request) -> web.Response:
        try:
            listed = await asyncio.to_thread(documents_service.cached_documents,
                                             ctx.project_root, ctx.hub, ctx.manifest)
            kinds = documents_service.kinds(await asyncio.to_thread(ctx.manifest))
        except ManifestError as e:
            return web.json_response({"error": str(e)}, status=500)
        return web.json_response({"documents": listed, "kinds": kinds})

    async def view_doc(request: web.Request) -> web.Response:
        path = request.query.get("path", "")
        try:
            found = await asyncio.to_thread(documents_service.cached_view,
                                            ctx.project_root, ctx.hub, ctx.manifest, path)
        except ManifestError as e:
            return web.json_response({"error": str(e)}, status=500)
        if found is None:
            return web.json_response({"error": "document not found"}, status=404)
        return web.json_response(found)

    app.router.add_get("/", list_docs)
    app.router.add_get("/view", view_doc)
