"""Rotas do monitor: iniciar, parar e varrer histórico."""
from aiohttp import web

from ...config import load_config
from ...database import db
from ...models.channel import list_channels
from ...models.product import list_products
from ...services.monitor import MAX_SCAN_DAYS

routes = web.RouteTableDef()


@routes.get("/api/status")
async def status(request: web.Request) -> web.Response:
    cfg = load_config()
    with db() as con:
        total = con.execute("SELECT COUNT(*) FROM offers WHERE ignored=0").fetchone()[0]
        notified = con.execute(
            "SELECT COUNT(*) FROM offers WHERE ignored=0 AND notified=1"
        ).fetchone()[0]
        ignored = con.execute("SELECT COUNT(*) FROM offers WHERE ignored=1").fetchone()[0]
    return web.json_response({
        "monitor": request.app["monitor"].status(),
        "setup": {
            "api": bool(cfg["TG_API_ID"] and cfg["TG_API_HASH"]),
            "session": bool(cfg["TG_SESSION"]),
            "bot": bool(cfg["BOT_TOKEN"]),
            "chat": bool(cfg["BOT_CHAT_ID"]),
        },
        "products_active": len(list_products(only_enabled=True)),
        "channels_active": len(list_channels(only_enabled=True)),
        "offers_total": total,
        "offers_notified": notified,
        "offers_ignored": ignored,
    })


@routes.post("/api/monitor/start")
async def monitor_start(request: web.Request) -> web.Response:
    monitor = request.app["monitor"]
    await monitor.stop()
    monitor.start()
    return web.json_response({"ok": True})


@routes.post("/api/monitor/stop")
async def monitor_stop(request: web.Request) -> web.Response:
    await request.app["monitor"].stop()
    return web.json_response({"ok": True})


@routes.post("/api/monitor/scan")
async def monitor_scan(request: web.Request) -> web.Response:
    data = await request.json() if request.can_read_body else {}
    days = data.get("days", 1)
    if not str(days).isdigit() or not 1 <= int(days) <= MAX_SCAN_DAYS:
        raise ValueError(f"Escolha entre 1 e {MAX_SCAN_DAYS} dias.")
    result = await request.app["monitor"].scan_history(int(days))
    return web.json_response({"ok": True, **result})
