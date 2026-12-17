"""Operações CRUD para canais monitorados."""
import re

from ..database import db, now


def clean_channel(raw: str) -> str:
    raw = (raw or "").strip()
    raw = re.sub(r"^(https?://)?(www\.)?(t|telegram)\.me/(s/)?", "", raw, flags=re.I)
    raw = raw.lstrip("@").split("/")[0].split("?")[0]
    if not re.fullmatch(r"[A-Za-z0-9_]{4,64}", raw):
        raise ValueError("Use o @ do canal ou o link t.me (ex.: @LopesPromo).")
    return raw


def list_channels(only_enabled: bool = False) -> list[dict]:
    with db() as con:
        sql = (
            "SELECT * FROM channels"
            + (" WHERE enabled=1" if only_enabled else "")
            + " ORDER BY added_at"
        )
        return [dict(r) for r in con.execute(sql)]


def add_channel(raw: str) -> str:
    username = clean_channel(raw)
    with db() as con:
        if con.execute("SELECT 1 FROM channels WHERE username=?", (username,)).fetchone():
            raise ValueError(f"@{username} já está na lista.")
        con.execute(
            "INSERT INTO channels (username, added_at) VALUES (?, ?)", (username, now())
        )
    return username


def set_channel_enabled(username: str, enabled: bool) -> None:
    with db() as con:
        con.execute(
            "UPDATE channels SET enabled=? WHERE username=?", (1 if enabled else 0, username)
        )


def delete_channel(username: str) -> None:
    with db() as con:
        con.execute("DELETE FROM channels WHERE username=?", (username,))
