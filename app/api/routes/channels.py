"""Rotas de canais: CRUD com reconexão automática do monitor."""
from aiohttp import web

from ...models.channel import (
    add_channel,
    delete_channel,
    list_channels,
    set_channel_enabled,
)

routes = web.RouteTableDef()


@routes.get("/api/channels")
async def channels_list(request: web.Request) -> web.Response:
    monitor = request.app["monitor"]
    items = list_channels()
    for c in items:
        c["status"] = monitor.channel_status.get(c["username"].lower())
    return web.json_response(items)


@routes.post("/api/channels")
async def channels_add(request: web.Request) -> web.Response:
    username = add_channel((await request.json()).get("username"))
    await request.app["monitor"].restart_if_running()
    return web.json_response({"ok": True, "username": username})


@routes.put("/api/channels/{username}")
async def channels_toggle(request: web.Request) -> web.Response:
    set_channel_enabled(
        request.match_info["username"], (await request.json()).get("enabled")
    )
    await request.app["monitor"].restart_if_running()
    return web.json_response({"ok": True})


@routes.delete("/api/channels/{username}")
async def channels_delete(request: web.Request) -> web.Response:
    delete_channel(request.match_info["username"])
    await request.app["monitor"].restart_if_running()
    return web.json_response({"ok": True})
