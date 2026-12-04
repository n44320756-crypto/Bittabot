"""Railway health check only; no web pages or admin HTTP endpoints."""
from aiohttp import web


async def health(request):
    return web.json_response({"ok": True, "data": {"service": "bittabot"}})


def build():
    app = web.Application()
    app.router.add_get("/healthz", health)
    return app
