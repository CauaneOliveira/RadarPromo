"""Radar de Ofertas — ponto de entrada.

Local:   python main.py              → abre http://127.0.0.1:8080
Railway: defina HOST=0.0.0.0 e DASHBOARD_PASSWORD (PORT vem do ambiente).

Flags:
  --reset-senha   Apaga a senha da aba Configuração para redefinição pelo painel.
"""
import logging
import sys

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

if "--reset-senha" in sys.argv:
    from app.database import init_db
    from app.models.auth import reset_settings_password

    init_db()
    reset_settings_password()
    print("Senha da aba Configuração apagada. Abra o painel para cadastrar uma nova.")
    sys.exit()

from aiohttp import web
from app.api.app import HOST, PORT, create_app

log = logging.getLogger("radar.main")

if __name__ == "__main__":
    app = create_app()
    log.info("Painel disponível em http://%s:%s", "127.0.0.1" if HOST == "0.0.0.0" else HOST, PORT)
    web.run_app(app, host=HOST, port=PORT, print=None)
