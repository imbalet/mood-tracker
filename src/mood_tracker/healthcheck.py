import asyncio
from typing import override

from aiohttp import web
from aiohttp.web_log import AccessLogger
from aiohttp.web_request import BaseRequest


class HealthAccessLogger(AccessLogger):
    """Suppress successful health probes while preserving other access logs."""

    @override
    def log(
        self, request: BaseRequest, response: web.StreamResponse, time: float
    ) -> None:
        if request.path == "/health" and 200 <= response.status < 300:
            return
        super().log(request, response, time)


async def health(_: web.Request) -> web.Response:
    """Return a minimal liveness response for Docker."""
    return web.json_response({"status": "ok"})


async def start_healthcheck_server(port: int) -> None:
    """Start the local HTTP liveness server until the task is cancelled."""
    app = web.Application()
    app.router.add_get("/health", health)
    runner = web.AppRunner(app, access_log_class=HealthAccessLogger)
    await runner.setup()
    site = web.TCPSite(runner, host="0.0.0.0", port=port)  # noqa: S104
    await site.start()
    try:
        await asyncio.Future[None]()
    finally:
        await runner.cleanup()
