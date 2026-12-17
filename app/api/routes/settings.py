"""Rotas de configuração: credenciais do Telegram, login, bot e senha do painel."""
import asyncio
import time

from aiohttp import web
from telethon import TelegramClient
from telethon.errors import SessionPasswordNeededError
from telethon.sessions import StringSession

from ...config import CONFIG_KEYS, SECRET_KEYS, load_config, save_config
from ...models.auth import (
    check_settings_password,
    has_settings_password,
    set_settings_password,
)
from ...services.notifier import bot_api
from ..middleware import new_settings_token, settings_unlocked

routes = web.RouteTableDef()


# --- Senha da aba Configuração ---

@routes.get("/api/settings/lock")
async def lock_state(request: web.Request) -> web.Response:
    return web.json_response({
        "has_password": has_settings_password(),
        "unlocked": settings_unlocked(request),
    })


@routes.post("/api/settings/setup")
async def lock_setup(request: web.Request) -> web.Response:
    if has_settings_password():
        raise ValueError("Já existe uma senha cadastrada.")
    set_settings_password((await request.json()).get("password", ""))
    return web.json_response({"ok": True, "token": new_settings_token(request)})


@routes.post("/api/settings/unlock")
async def lock_unlock(request: web.Request) -> web.Response:
    attempts: dict = request.app["failed_attempts"]
    wait = attempts["until"] - time.monotonic()
    if wait > 0:
        raise ValueError(f"Muitas tentativas. Aguarde {int(wait) + 1} s.")
    if not check_settings_password((await request.json()).get("password", "")):
        attempts["count"] += 1
        if attempts["count"] >= 5:
            attempts.update(count=0, until=time.monotonic() + 30)
        await asyncio.sleep(0.7)
        return web.json_response({"error": "Senha incorreta."}, status=403)
    attempts["count"] = 0
    return web.json_response({"ok": True, "token": new_settings_token(request)})


@routes.post("/api/settings/relock")
async def lock_relock(request: web.Request) -> web.Response:
    request.app["settings_tokens"].pop(request.headers.get("X-Settings-Token", ""), None)
    return web.json_response({"ok": True})


@routes.post("/api/settings/change")
async def lock_change(request: web.Request) -> web.Response:
    data = await request.json()
    if not check_settings_password(data.get("current", "")):
        await asyncio.sleep(0.7)
        raise ValueError("A senha atual está incorreta.")
    set_settings_password(data.get("new", ""))
    request.app["settings_tokens"].clear()
    return web.json_response({"ok": True, "token": new_settings_token(request)})


# --- Credenciais ---

@routes.get("/api/config")
async def get_config(_: web.Request) -> web.Response:
    cfg = load_config()
    return web.json_response({
        k: ("•" * 8 if v else "") if k in SECRET_KEYS else v for k, v in cfg.items()
    })


@routes.post("/api/config")
async def set_config(request: web.Request) -> web.Response:
    data = await request.json()
    updates = {
        k: v
        for k, v in data.items()
        if k in CONFIG_KEYS and v and not str(v).startswith("•")
    }
    if "TG_API_ID" in updates and not str(updates["TG_API_ID"]).strip().isdigit():
        raise ValueError("O API ID deve conter apenas números.")
    save_config(updates)
    return web.json_response({"ok": True})


# --- Login pelo código do Telegram ---

@routes.post("/api/login/send-code")
async def send_code(request: web.Request) -> web.Response:
    phone = (await request.json()).get("phone", "").strip()
    cfg = load_config()
    if not (cfg["TG_API_ID"] and cfg["TG_API_HASH"]):
        raise ValueError("Salve o API ID e o API Hash primeiro.")
    login_state: dict = request.app["login_state"]
    if old := login_state.get("client"):
        await old.disconnect()
    client = TelegramClient(StringSession(), int(cfg["TG_API_ID"]), cfg["TG_API_HASH"])
    await client.connect()
    sent = await client.send_code_request(phone)
    login_state.update(client=client, phone=phone, hash=sent.phone_code_hash)
    return web.json_response({"ok": True})


@routes.post("/api/login/verify")
async def verify_code(request: web.Request) -> web.Response:
    data = await request.json()
    login_state: dict = request.app["login_state"]
    client: TelegramClient | None = login_state.get("client")
    if not client:
        raise ValueError("Peça o código novamente.")
    try:
        if data.get("password"):
            await client.sign_in(password=data["password"])
        else:
            await client.sign_in(
                login_state["phone"],
                data.get("code", "").strip(),
                phone_code_hash=login_state["hash"],
            )
    except SessionPasswordNeededError:
        return web.json_response({"ok": False, "need_password": True})
    me = await client.get_me()
    save_config({"TG_SESSION": client.session.save()})
    await client.disconnect()
    login_state.clear()
    return web.json_response({"ok": True, "name": me.first_name})


# --- Bot do Telegram ---

@routes.post("/api/bot/detect-chat")
async def detect_chat(_: web.Request) -> web.Response:
    cfg = load_config()
    if not cfg["BOT_TOKEN"]:
        raise ValueError("Salve o token do bot primeiro.")
    updates = await bot_api(cfg["BOT_TOKEN"], "getUpdates")
    for update in reversed(updates):
        chat = (update.get("message") or {}).get("chat")
        if chat:
            save_config({"BOT_CHAT_ID": chat["id"]})
            return web.json_response({
                "ok": True,
                "chat_id": chat["id"],
                "name": chat.get("first_name") or chat.get("title"),
            })
    raise ValueError("Nenhuma conversa encontrada. Abra o bot no Telegram, envie /start e tente de novo.")


@routes.post("/api/bot/test")
async def bot_test(_: web.Request) -> web.Response:
    cfg = load_config()
    await bot_api(cfg["BOT_TOKEN"], "sendMessage", {
        "chat_id": cfg["BOT_CHAT_ID"],
        "text": "✅ Radar conectado! Você receberá aqui as ofertas dos produtos que cadastrou.",
    })
    return web.json_response({"ok": True})
