"""Gerenciamento de configuração: variáveis de ambiente, criptografia, persistência no .env."""
import base64
import os
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

_PROJECT_ROOT = Path(__file__).parent.parent
# Caminho absoluto: funciona independente do diretório atual (importante no Termux)
ENV_FILE = os.getenv("ENV_FILE", str(_PROJECT_ROOT / ".env"))
CONFIG_KEYS = ["TG_API_ID", "TG_API_HASH", "TG_SESSION", "BOT_TOKEN", "BOT_CHAT_ID"]
SECRET_KEYS = {"TG_API_HASH", "TG_SESSION", "BOT_TOKEN"}
ENCRYPTED_PREFIX = "enc:v1:"


def _is_termux() -> bool:
    return bool(os.getenv("TERMUX_VERSION")) or os.getenv("PREFIX", "").startswith(
        "/data/data/com.termux/"
    )


def _uses_data_volume() -> bool:
    return os.path.isdir("/data") and not _is_termux()


def _config_key_path() -> str:
    configured = os.getenv("CONFIG_KEY_FILE")
    if configured:
        return configured
    if _uses_data_volume():
        return "/data/.radar-config.key"
    return str(Path(__file__).parent.parent / ".radar-config.key")


def _config_cipher() -> Fernet:
    raw_key = os.getenv("CONFIG_ENCRYPTION_KEY", "")
    if raw_key:
        try:
            return Fernet(raw_key.encode())
        except Exception:
            pass
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"radar-switch2-config",
            iterations=480000,
        )
        return Fernet(base64.urlsafe_b64encode(kdf.derive(raw_key.encode())))

    password = os.getenv("DASHBOARD_PASSWORD", "")
    if password:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=b"radar-switch2-dashboard",
            iterations=480000,
        )
        return Fernet(base64.urlsafe_b64encode(kdf.derive(password.encode())))

    key_path = Path(_config_key_path())
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if not key_path.exists():
        key_path.write_bytes(Fernet.generate_key())
        try:
            os.chmod(key_path, 0o600)
        except OSError:
            pass
    return Fernet(key_path.read_bytes().strip())


def encrypt_secret(value: str) -> str:
    value = str(value).strip()
    if not value or value.startswith(ENCRYPTED_PREFIX):
        return value
    return ENCRYPTED_PREFIX + _config_cipher().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    value = str(value).strip()
    if not value or not value.startswith(ENCRYPTED_PREFIX):
        return value
    try:
        return _config_cipher().decrypt(value[len(ENCRYPTED_PREFIX):].encode()).decode()
    except InvalidToken as exc:
        raise RuntimeError(
            "Não foi possível descriptografar a configuração. Confira a chave de criptografia."
        ) from exc


def read_env_file(path: str = ENV_FILE) -> dict:
    values: dict = {}
    if not os.path.exists(path):
        return values
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_config() -> dict:
    """Carrega configuração: env vars sobrescritas pelo .env salvo pela interface."""
    cfg = {k: os.environ.get(k, "") for k in CONFIG_KEYS}
    cfg.update({k: v for k, v in read_env_file().items() if k in CONFIG_KEYS})
    for key in SECRET_KEYS:
        cfg[key] = decrypt_secret(cfg[key])
    return cfg


def save_config(updates: dict) -> None:
    """Persiste atualizações no .env, cifrando os segredos."""
    current = read_env_file()
    for key, value in updates.items():
        if key in CONFIG_KEYS and value is not None:
            value = str(value).strip()
            current[key] = encrypt_secret(value) if key in SECRET_KEYS else value
    for key in SECRET_KEYS:
        if current.get(key):
            current[key] = encrypt_secret(current[key])
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.write("# Gerado pela interface do Radar. Não compartilhe este arquivo.\n")
        for key, value in current.items():
            if value:
                f.write(f"{key}={value}\n")
