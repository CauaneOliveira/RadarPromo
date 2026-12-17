"""Gera uma TG_SESSION para usar nas variáveis de ambiente.

Uso: python scripts/generate_session.py
"""
from telethon.sessions import StringSession
from telethon.sync import TelegramClient

api_id = int(input("API ID: ").strip())
api_hash = input("API HASH: ").strip()
phone = input("Número Telegram com código do país (ex. +55...): ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    client.start(phone=phone)
    print("\nSUA TG_SESSION (guarde como segredo; não envie em chats):\n")
    print(client.session.save())
