"""Exibe o BOT_CHAT_ID a partir das últimas mensagens recebidas pelo bot.

Uso: BOT_TOKEN=<token> python scripts/get_chat_id.py
"""
import os
import requests

token = os.environ["BOT_TOKEN"]
data = requests.get(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20).json()
if not data.get("ok"):
    raise SystemExit(data)
for update in data.get("result", []):
    chat = update.get("message", {}).get("chat", {})
    if chat:
        print("BOT_CHAT_ID =", chat.get("id"))
