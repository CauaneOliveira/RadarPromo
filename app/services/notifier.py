"""Integração com a Bot API do Telegram: envio de notificações."""
import aiohttp


async def bot_api(token: str, method: str, payload: dict | None = None) -> dict:
    url = f"https://api.telegram.org/bot{token}/{method}"
    async with aiohttp.ClientSession() as session:
        async with session.post(url, json=payload or {}) as response:
            data = await response.json()
    if not data.get("ok"):
        raise RuntimeError(data.get("description") or str(data))
    return data["result"]


def build_notification(channel: str, message_id: int, result: dict, text: str) -> str:
    return (
        f"🎯 NOVA OFERTA — {', '.join(result['matches']).upper()}\n\n"
        f"💰 Preço identificado: {result['price'] or 'Não identificado'}\n"
        f"🔗 Link de compra: {result['link'] or 'Não identificado'}\n"
        f"📣 Canal: @{channel}\n"
        f"🗨️ Mensagem original:\n{text[:2500]}\n\n"
        f"🔎 Abrir publicação: https://t.me/{channel}/{message_id}"
    )
