"""Rotas de ofertas: listagem, detalhe, arquivamento, encaminhamento e histórico de preços."""
from aiohttp import web

from ...database import db
from ...models.offer import (
    clear_offers,
    list_offers,
    price_history,
    set_offer_ignored,
)
from ...services.analyzer import analyze
from ...services.notifier import bot_api, build_notification
from ...config import load_config
from ...services.monitor import MAX_SCAN_DAYS

routes = web.RouteTableDef()


@routes.get("/api/offers")
async def offers_list(request: web.Request) -> web.Response:
    include_ignored = request.query.get("include_ignored") == "1"
    return web.json_response(list_offers(include_ignored=include_ignored))


@routes.get("/api/offers/{channel}/{message_id}")
async def offer_detail(request: web.Request) -> web.Response:
    channel = request.match_info["channel"]
    message_id = int(request.match_info["message_id"])
    with db() as con:
        offer = con.execute(
            "SELECT * FROM offers WHERE channel=? AND message_id=?", (channel, message_id)
        ).fetchone()
    if not offer:
        raise web.HTTPNotFound(reason="Oferta não encontrada.")
    return web.json_response(dict(offer))


@routes.put("/api/offers/{channel}/{message_id}")
async def offer_set_ignored(request: web.Request) -> web.Response:
    channel = request.match_info["channel"]
    message_id = int(request.match_info["message_id"])
    ignored = (await request.json()).get("ignored")
    if not isinstance(ignored, bool):
        raise ValueError("Informe se a oferta deve ser ignorada.")
    if not set_offer_ignored(channel, message_id, ignored):
        raise web.HTTPNotFound(reason="Oferta não encontrada.")
    return web.json_response({"ok": True, "ignored": ignored})


@routes.post("/api/offers/{channel}/{message_id}/forward")
async def offer_forward(request: web.Request) -> web.Response:
    channel = request.match_info["channel"]
    message_id = int(request.match_info["message_id"])
    with db() as con:
        offer = con.execute(
            "SELECT * FROM offers WHERE channel=? AND message_id=?", (channel, message_id)
        ).fetchone()
    if not offer:
        raise web.HTTPNotFound(reason="Oferta não encontrada.")
    cfg = load_config()
    if not cfg["BOT_TOKEN"] or not cfg["BOT_CHAT_ID"]:
        raise ValueError("Configure e vincule o bot do Telegram antes de encaminhar ofertas.")
    result = {
        "matches": offer["products"].split(", "),
        "price": offer["price"],
        "link": offer["link"],
    }
    await bot_api(cfg["BOT_TOKEN"], "sendMessage", {
        "chat_id": cfg["BOT_CHAT_ID"],
        "text": build_notification(channel, message_id, result, offer["text"] or ""),
    })
    return web.json_response({"ok": True})


@routes.get("/api/prices")
async def prices(request: web.Request) -> web.Response:
    days_raw = request.query.get("days", "7")
    days = int(days_raw) if days_raw.isdigit() else 7
    return web.json_response(price_history(max(1, min(days, MAX_SCAN_DAYS))))


@routes.delete("/api/offers")
async def offers_clear(_: web.Request) -> web.Response:
    clear_offers()
    return web.json_response({"ok": True})


@routes.post("/api/test")
async def test_filter(request: web.Request) -> web.Response:
    data = await request.json()
    return web.json_response(analyze(data.get("text", "")))
