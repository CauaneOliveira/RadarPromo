"""Middlewares de autenticação, controle de acesso às configurações e tratamento de erros."""
import base64
import logging
import secrets
import time

from aiohttp import web

log = logging.getLogger("radar.web")

SETTINGS_TTL = 15 * 60
PROTECTED = ("/api/config", "/api/login/", "/api/bot/", "/api/settings/change")


def settings_unlocked(request: web.Request) -> bool:
    tokens: dict = request.app["settings_tokens"]
    token = request.headers.get("X-Settings-Token", "")
    expires = tokens.get(token)
    if not expires or expires < time.monotonic():
        tokens.pop(token, None)
        return False
    tokens[token] = time.monotonic() + SETTINGS_TTL
    return True


def new_settings_token(request: web.Request) -> str:
    token = secrets.token_urlsafe(32)
    request.app["settings_tokens"][token] = time.monotonic() + SETTINGS_TTL
    return token


@web.middleware
async def error_middleware(request: web.Request, handler):
    try:
        return await handler(request)
    except web.HTTPException:
        raise
    except Exception as exc:
        log.exception("Erro na API")
        return web.json_response({"error": str(exc)}, status=400)


@web.middleware
async def auth_middleware(request: web.Request, handler):
    password: str = request.app["password"]
    local_only: bool = request.app["local_only"]
    if password:
        header = request.headers.get("Authorization", "")
        ok = False
        if header.startswith("Basic "):
            try:
                _, pw = base64.b64decode(header[6:]).decode().split(":", 1)
                ok = secrets.compare_digest(pw, password)
            except Exception:
                pass
        if not ok:
            return web.Response(status=401, headers={"WWW-Authenticate": 'Basic realm="Radar"'})
    elif (
        not local_only
        and request.path.startswith("/api/")
        and request.method != "GET"
        and request.path != "/api/test"
    ):
        return web.json_response(
            {"error": "Defina DASHBOARD_PASSWORD para alterar configurações remotamente."},
            status=403,
        )
    return await handler(request)


@web.middleware
async def settings_lock_middleware(request: web.Request, handler):
    if request.path.startswith(PROTECTED) and not settings_unlocked(request):
        return web.json_response(
            {"error": "Configuração bloqueada. Digite a senha.", "locked": True}, status=401
        )
    return await handler(request)
