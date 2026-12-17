"""Operações de banco para ofertas: registro, arquivamento e histórico."""
import re
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher

from ..database import db, now
from ..services.analyzer import normalize, URL_RE, PRICE_RE

AUTO_ARCHIVE_SIMILARITY = 0.90


def save_offer(
    channel: str,
    message_id: int,
    result: dict,
    text: str,
    posted_at: str | None,
) -> bool:
    with db() as con:
        cur = con.execute(
            """INSERT OR IGNORE INTO offers
               (channel, message_id, products, price, price_value, link, text, posted_at, found_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                channel,
                message_id,
                ", ".join(result["matches"]),
                result["price"],
                result["price_value"],
                result["link"],
                text,
                posted_at,
                now(),
            ),
        )
        return cur.rowcount > 0


def is_notified(channel: str, message_id: int) -> bool:
    with db() as con:
        row = con.execute(
            "SELECT notified FROM offers WHERE channel=? AND message_id=?",
            (channel, message_id),
        ).fetchone()
        return bool(row and row[0])


def mark_notified(channel: str, message_id: int) -> None:
    with db() as con:
        con.execute(
            "UPDATE offers SET notified=1 WHERE channel=? AND message_id=?",
            (channel, message_id),
        )


def offer_archive_state(channel: str, message_id: int) -> tuple[bool, str]:
    with db() as con:
        row = con.execute(
            "SELECT ignored, ignored_by FROM offers WHERE channel=? AND message_id=?",
            (channel, message_id),
        ).fetchone()
        return (bool(row["ignored"]), row["ignored_by"] or "") if row else (False, "")


def set_offer_ignored(
    channel: str, message_id: int, ignored: bool, source: str | None = None
) -> bool:
    with db() as con:
        ignored_by = (source or "manual") if ignored else "restored"
        cur = con.execute(
            "UPDATE offers SET ignored=?, ignored_by=? WHERE channel=? AND message_id=?",
            (1 if ignored else 0, ignored_by, channel, message_id),
        )
        return cur.rowcount > 0


def _normalize_offer_text(text: str) -> str:
    text = normalize(URL_RE.sub(" ", text or ""))
    text = PRICE_RE.sub(" price ", text)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def is_similar_to_manually_ignored(products: list[str], text: str) -> bool:
    candidate = _normalize_offer_text(text)
    if len(candidate) < 40:
        return False
    names = set(products)
    with db() as con:
        archived = con.execute(
            "SELECT products, text FROM offers WHERE ignored=1 AND ignored_by='manual'"
        ).fetchall()
    for offer in archived:
        if not names.intersection(offer["products"].split(", ")):
            continue
        reference = _normalize_offer_text(offer["text"])
        if (
            len(reference) >= 40
            and SequenceMatcher(None, candidate, reference, autojunk=False).ratio()
            >= AUTO_ARCHIVE_SIMILARITY
        ):
            return True
    return False


def list_offers(limit: int = 200, include_ignored: bool = False) -> list[dict]:
    where = "" if include_ignored else " WHERE ignored=0"
    with db() as con:
        rows = con.execute(
            f"SELECT * FROM offers{where} ORDER BY COALESCE(posted_at, found_at) DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def price_history(days: int) -> dict:
    """Ofertas com preço identificado nos últimos `days` dias, da mais antiga para a mais nova."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    with db() as con:
        rows = con.execute(
            """SELECT channel, message_id, products, price, price_value,
                      COALESCE(posted_at, found_at) AS at, notified
               FROM offers
               WHERE ignored=0 AND COALESCE(posted_at, found_at) >= ?
               ORDER BY at""",
            (since,),
        ).fetchall()
    with_price = [dict(r) for r in rows if r["price_value"]]
    return {"points": with_price, "without_price": len(rows) - len(with_price)}


def clear_offers() -> None:
    with db() as con:
        con.execute("DELETE FROM offers")
