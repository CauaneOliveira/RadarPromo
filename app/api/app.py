"""Factory da aplicação aiohttp: registra rotas, middlewares e hooks de ciclo de vida."""
import logging
import os
import webbrowser
from pathlib import Path

from aiohttp import web

from ..config import CONFIG_KEYS, load_config
from ..database import init_db
from ..models.channel import list_channels
from ..services.monitor import Monitor
from .middleware import auth_middleware, error_middleware, settings_lock_middleware
from .routes import channels, monitor, offers, products, settings

log = logging.getLogger("radar.web")

HOST: str = os.getenv("HOST", "127.0.0.1")
PORT: int = int(os.getenv("PORT", "8080"))

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
STATIC = _PROJECT_ROOT / "static"


async def _on_startup(app: web.Application) -> None:
    init_db()
    cfg = load_config()
    if all(cfg.get(k) for k in CONFIG_KEYS) and list_channels(only_enabled=True):
        app["monitor"].start()
    else:
        log.info("Configuração incompleta: conclua o assistente no painel.")
    if app["local_only"] and not os.getenv("NO_BROWSER"):
        webbrowser.open(f"http://127.0.0.1:{PORT}")


async def _on_cleanup(app: web.Application) -> None:
    await app["monitor"].stop()


async def _index(_: web.Request) -> web.Response:
    return web.FileResponse(STATIC / "index.html")


def create_app() -> web.Application:
    """Cria e configura a aplicação aiohttp."""
    app = web.Application(
        middlewares=[error_middleware, auth_middleware, settings_lock_middleware]
    )

    app["monitor"] = Monitor()
    app["login_state"] = {}
    app["settings_tokens"] = {}
    app["failed_attempts"] = {"count": 0, "until": 0.0}
    app["password"] = os.getenv("DASHBOARD_PASSWORD", "")
    app["local_only"] = HOST in ("127.0.0.1", "localhost")

    app.router.add_get("/", _index)
    app.add_routes(offers.routes)
    app.add_routes(products.routes)
    app.add_routes(channels.routes)
    app.add_routes(settings.routes)
    app.add_routes(monitor.routes)
    app.router.add_static("/static", STATIC)

    app.on_startup.append(_on_startup)
    app.on_cleanup.append(_on_cleanup)

    return app
