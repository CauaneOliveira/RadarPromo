"""Monitor do Telegram: acompanha canais em tempo real e recupera mensagens offline."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from telethon import TelegramClient, events, utils
from telethon.sessions import StringSession

from ..config import load_config, CONFIG_KEYS
from ..database import db, now
from ..models.channel import list_channels
from ..models.offer import (
    is_notified,
    is_similar_to_manually_ignored,
    mark_notified,
    offer_archive_state,
    save_offer,
    set_offer_ignored,
)
from .analyzer import analyze
from .notifier import bot_api, build_notification

log = logging.getLogger("radar.monitor")

MAX_SCAN_DAYS = 30


class Monitor:
    def __init__(self) -> None:
        self.state = "parado"
        self.error: str | None = None
        self.started_at: str | None = None
        self.last_event_at: str | None = None
        self.messages_seen = 0
        self.channel_status: dict = {}
        self.client: TelegramClient | None = None
        self._peers: dict = {}
        self._task: asyncio.Task | None = None
        self.reconnects = 0
        self._offline_since: datetime | None = None
        self.scan: dict | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def status(self) -> dict:
        return {
            "state": self.state,
            "error": self.error,
            "started_at": self.started_at,
            "last_event_at": self.last_event_at,
            "messages_seen": self.messages_seen,
            "listening": len(self._peers),
            "reconnects": self.reconnects,
            "scan": self.scan,
        }

    def start(self) -> None:
        if not self.running:
            self._task = asyncio.create_task(self._supervise())

    async def stop(self) -> None:
        if self.client:
            await self.client.disconnect()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
        self._task = None
        self.client = None
        self._peers = {}
        self._offline_since = None
        self.state, self.error = "parado", None

    async def restart_if_running(self) -> None:
        if self.running:
            await self.stop()
            self.start()

    async def _supervise(self) -> None:
        """Mantém o monitor vivo com reconexão com backoff exponencial (5 s → 5 min)."""
        delay = 5
        while True:
            started = asyncio.get_running_loop().time()
            fatal = await self._run()
            if fatal:
                return
            self._offline_since = self._offline_since or datetime.now(timezone.utc)
            if asyncio.get_running_loop().time() - started > 120:
                delay = 5
            self.reconnects += 1
            self.state = "conectando"
            reason = (self.error or "Conexão perdida").split(" — ")[0]
            self.error = f"{reason} — tentando de novo em {delay} s"
            log.warning("Monitor caiu; reconectando em %d s", delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 300)

    async def _watchdog(self) -> None:
        """Verifica a cada 3 min se o Telegram responde; se não, força reconexão."""
        while True:
            await asyncio.sleep(180)
            try:
                await asyncio.wait_for(self.client.get_me(), timeout=30)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.warning("Telegram não respondeu; forçando reconexão")
                self.error = "Sem resposta do Telegram"
                await self.client.disconnect()
                return

    async def _catch_up(self, entities: list, cfg: dict) -> None:
        """Processa mensagens publicadas durante o período offline."""
        since = self._offline_since - timedelta(minutes=2)
        found = 0
        for entity in entities:
            username = self._peers.get(utils.get_peer_id(entity))
            try:
                async for msg in self.client.iter_messages(entity, limit=200):
                    if msg.date and msg.date < since:
                        break
                    if await self.process(username, msg, cfg, notify=True):
                        found += 1
            except Exception as exc:
                log.warning("Falha ao recuperar mensagens de @%s: %s", username, exc)
        log.info("Recuperação após queda: %d oferta(s) no período offline", found)

    async def _run(self) -> bool:
        cfg = load_config()
        missing = [k for k in CONFIG_KEYS if not cfg.get(k)]
        channels = [c["username"] for c in list_channels(only_enabled=True)]
        if missing:
            self.state, self.error = "erro", "Configuração incompleta: " + ", ".join(missing)
            return True
        if not channels:
            self.state, self.error = "erro", "Adicione pelo menos um canal ativo."
            return True

        self.state = "conectando"
        self.channel_status = {}
        self._peers = {}
        watchdog = None
        try:
            self.client = TelegramClient(
                StringSession(cfg["TG_SESSION"]), int(cfg["TG_API_ID"]), cfg["TG_API_HASH"]
            )
            await self.client.connect()
            if not await self.client.is_user_authorized():
                self.state, self.error = (
                    "erro",
                    "Sessão do Telegram inválida ou expirada. Faça login novamente.",
                )
                return True

            entities = []
            for username in channels:
                try:
                    entity = await self.client.get_entity(username)
                    entities.append(entity)
                    self._peers[utils.get_peer_id(entity)] = username
                    self.channel_status[username.lower()] = {
                        "ok": True,
                        "title": getattr(entity, "title", username),
                    }
                except Exception as exc:
                    log.warning("Canal @%s indisponível: %s", username, exc)
                    self.channel_status[username.lower()] = {
                        "ok": False,
                        "error": "Canal não encontrado ou inacessível",
                    }

            if not entities:
                raise RuntimeError("Nenhum dos canais pôde ser acessado. Confira os nomes na aba Canais.")

            @self.client.on(events.NewMessage(chats=entities))
            async def handler(event):
                self.messages_seen += 1
                self.last_event_at = now()
                username = self._peers.get(event.chat_id)
                if username:
                    await self.process(username, event.message, cfg, notify=True)

            self.state, self.error = "ativo", None
            self.started_at = self.started_at or now()
            log.info("Monitorando %d canal(is): %s", len(entities), ", ".join(self._peers.values()))

            if self._offline_since:
                await self._catch_up(entities, cfg)
                self._offline_since = None

            watchdog = asyncio.create_task(self._watchdog())
            await self.client.run_until_disconnected()
            self.error = self.error or "Conexão encerrada"
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.exception("Falha no monitor")
            self.error = str(exc)
        finally:
            if watchdog:
                watchdog.cancel()
            if self.client:
                await self.client.disconnect()
        return False

    async def process(self, channel: str, msg, cfg: dict, notify: bool) -> bool:
        text = msg.message or ""
        if not text:
            return False
        ignored, archive_source = offer_archive_state(channel, msg.id)
        if ignored or archive_source == "restored":
            return False
        result = analyze(text)
        if not result["matches"]:
            return False
        save_offer(channel, msg.id, result, text, msg.date.isoformat() if msg.date else None)
        if is_similar_to_manually_ignored(result["matches"], text):
            set_offer_ignored(channel, msg.id, True, source="automatic")
            log.info(
                "Oferta arquivada automaticamente: @%s/%s (%s)",
                channel, msg.id, ", ".join(result["matches"]),
            )
            return True
        if notify and not is_notified(channel, msg.id):
            try:
                await bot_api(cfg["BOT_TOKEN"], "sendMessage", {
                    "chat_id": cfg["BOT_CHAT_ID"],
                    "text": build_notification(channel, msg.id, result, text),
                })
                mark_notified(channel, msg.id)
                log.info(
                    "Oferta enviada: @%s/%s (%s)", channel, msg.id, ", ".join(result["matches"])
                )
            except Exception:
                log.exception("Falha ao enviar notificação")
        return True

    async def search_messages(self, query: str, per_channel: int = 8, total: int = 40) -> list[dict]:
        """Busca mensagens com um termo em todos os canais (para usar como exemplo)."""
        if self.state != "ativo" or not self.client:
            raise RuntimeError("Ligue o monitor para procurar mensagens nos canais.")
        query = (query or "").strip()
        if len(query) < 2:
            raise ValueError("Digite pelo menos 2 letras para procurar.")
        results = []
        for username in list(self._peers.values()):
            try:
                async for msg in self.client.iter_messages(username, search=query, limit=per_channel):
                    if msg.message:
                        results.append({
                            "channel": username,
                            "message_id": msg.id,
                            "date": msg.date.isoformat() if msg.date else None,
                            "text": msg.message[:4000],
                        })
            except Exception as exc:
                log.warning("Busca em @%s falhou: %s", username, exc)
        results.sort(key=lambda r: r["date"] or "", reverse=True)
        return results[:total]

    async def scan_history(self, days: int = 1, max_per_channel: int = 5000) -> dict:
        """Procura ofertas publicadas nos últimos `days` dias em cada canal (sem notificar)."""
        if self.state != "ativo" or not self.client:
            raise RuntimeError("Inicie o monitor antes de buscar no histórico.")
        if self.scan:
            raise RuntimeError("Já existe uma busca em andamento. Aguarde ela terminar.")
        days = max(1, min(int(days), MAX_SCAN_DAYS))
        since = datetime.now(timezone.utc) - timedelta(days=days)
        channels = list(self._peers.values())
        cfg = load_config()

        with db() as con:
            before = con.execute("SELECT COUNT(*) FROM offers").fetchone()[0]

        found = read = 0
        self.scan = {"days": days, "done": 0, "total": len(channels), "channel": None, "found": 0}
        try:
            for username in channels:
                self.scan["channel"] = username
                async for msg in self.client.iter_messages(username, limit=max_per_channel):
                    if msg.date and msg.date < since:
                        break
                    read += 1
                    if await self.process(username, msg, cfg, notify=False):
                        found += 1
                        self.scan["found"] = found
                self.scan["done"] += 1
        finally:
            self.scan = None

        with db() as con:
            after = con.execute("SELECT COUNT(*) FROM offers").fetchone()[0]

        return {
            "found": found,
            "new": after - before,
            "read": read,
            "days": days,
            "channels": len(channels),
        }
