"""Gerenciamento da senha de acesso à aba Configuração."""
import hashlib
import hmac
import secrets

from ..database import db


def _hash_password(password: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000).hex()


def has_settings_password() -> bool:
    with db() as con:
        return con.execute("SELECT 1 FROM meta WHERE key='settings_pw'").fetchone() is not None


def set_settings_password(password: str) -> None:
    if len(password or "") < 4:
        raise ValueError("A senha precisa ter pelo menos 4 caracteres.")
    salt = secrets.token_bytes(16)
    with db() as con:
        con.execute(
            "INSERT OR REPLACE INTO meta VALUES ('settings_pw', ?)",
            (salt.hex() + "$" + _hash_password(password, salt),),
        )


def check_settings_password(password: str) -> bool:
    with db() as con:
        row = con.execute("SELECT value FROM meta WHERE key='settings_pw'").fetchone()
    if not row:
        return False
    salt_hex, digest = row[0].split("$", 1)
    return hmac.compare_digest(
        _hash_password(password or "", bytes.fromhex(salt_hex)), digest
    )


def reset_settings_password() -> None:
    with db() as con:
        con.execute("DELETE FROM meta WHERE key='settings_pw'")
