"""Conexão SQLite, resolução de caminho e migrações de schema."""
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .config import read_env_file, _is_termux, _uses_data_volume

_DEFAULT_PRODUCT = {
    "name": "Nintendo Switch 2",
    "terms": "switch 2/switch2",
    "exclude": "capa, case, película, bolsa, controle, joy-con, carregador, suporte, jogo",
    "max_price": None,
    "example": (
        "🔥 BAIXOU! Console Nintendo Switch 2 — 256GB\n\n"
        "💰 R$ 3.499,00 à vista no Pix\n"
        "🛒 https://www.loja-exemplo.com.br/switch-2"
    ),
}


def default_db_path() -> str:
    if os.getenv("DB_PATH"):
        return os.environ["DB_PATH"]
    if _uses_data_volume():
        return "/data/offers.db"
    return str(Path(__file__).parent.parent / "data" / "offers.db")


DB_PATH: str = default_db_path()


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def init_db() -> None:
    """Cria e migra todas as tabelas necessárias."""
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("""CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            terms TEXT NOT NULL,
            exclude TEXT NOT NULL DEFAULT '',
            max_price REAL,
            example TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1
        )""")

        product_cols = [r[1] for r in con.execute("PRAGMA table_info(products)")]
        if "example" not in product_cols:
            con.execute("ALTER TABLE products ADD COLUMN example TEXT NOT NULL DEFAULT ''")
        con.execute(
            "UPDATE products SET example=? WHERE name=? AND (example IS NULL OR TRIM(example)='')",
            (_DEFAULT_PRODUCT["example"], _DEFAULT_PRODUCT["name"]),
        )

        con.execute("""CREATE TABLE IF NOT EXISTS product_examples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            text TEXT NOT NULL,
            should_match INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )""")

        if not con.execute("SELECT 1 FROM meta WHERE key='examples_migrated'").fetchone():
            for pid, example in con.execute(
                "SELECT id, example FROM products WHERE TRIM(example) != ''"
            ).fetchall():
                con.execute(
                    "INSERT INTO product_examples (product_id, text, should_match, created_at) VALUES (?, ?, 1, ?)",
                    (pid, example, now()),
                )
            con.execute("INSERT INTO meta VALUES ('examples_migrated', '1')")

        con.execute("""CREATE TABLE IF NOT EXISTS channels (
            username TEXT PRIMARY KEY COLLATE NOCASE,
            enabled INTEGER NOT NULL DEFAULT 1,
            added_at TEXT NOT NULL
        )""")

        # Migra tabela de ofertas da versão de canal único.
        cols = [r[1] for r in con.execute("PRAGMA table_info(offers)")]
        if cols and "products" not in cols:
            con.execute("ALTER TABLE offers RENAME TO offers_old")

        con.execute("""CREATE TABLE IF NOT EXISTS offers (
            channel TEXT NOT NULL COLLATE NOCASE,
            message_id INTEGER NOT NULL,
            products TEXT NOT NULL,
            price TEXT,
            price_value REAL,
            link TEXT,
            text TEXT,
            posted_at TEXT,
            found_at TEXT NOT NULL,
            notified INTEGER NOT NULL DEFAULT 0,
            ignored INTEGER NOT NULL DEFAULT 0,
            ignored_by TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (channel, message_id)
        )""")

        offer_cols = [r[1] for r in con.execute("PRAGMA table_info(offers)")]
        if "ignored" not in offer_cols:
            con.execute("ALTER TABLE offers ADD COLUMN ignored INTEGER NOT NULL DEFAULT 0")
        if "ignored_by" not in offer_cols:
            con.execute("ALTER TABLE offers ADD COLUMN ignored_by TEXT NOT NULL DEFAULT ''")
        con.execute("UPDATE offers SET ignored_by='manual' WHERE ignored=1 AND ignored_by=''")

        if cols and "products" not in cols:
            con.execute("""INSERT OR IGNORE INTO offers
                (channel, message_id, products, price, link, text, posted_at, found_at, notified)
                SELECT channel, message_id, 'Nintendo Switch 2', price, link, text, posted_at, found_at, notified
                FROM offers_old""")
            con.execute("DROP TABLE offers_old")

        seeded = {r[0] for r in con.execute("SELECT key FROM meta")}
        if "products_seeded" not in seeded:
            pid = con.execute(
                "INSERT INTO products (name, terms, exclude, max_price, example, enabled) VALUES (?, ?, ?, ?, ?, 1)",
                (
                    _DEFAULT_PRODUCT["name"],
                    _DEFAULT_PRODUCT["terms"],
                    _DEFAULT_PRODUCT["exclude"],
                    _DEFAULT_PRODUCT["max_price"],
                    _DEFAULT_PRODUCT["example"],
                ),
            ).lastrowid
            con.execute(
                "INSERT INTO product_examples (product_id, text, should_match, created_at) VALUES (?, ?, 1, ?)",
                (pid, _DEFAULT_PRODUCT["example"], now()),
            )
            con.execute("INSERT INTO meta VALUES ('products_seeded', '1')")

        if "channels_seeded" not in seeded:
            first = (
                os.getenv("SOURCE_CHANNEL")
                or read_env_file().get("SOURCE_CHANNEL")
                or "LopesPromo"
            )
            con.execute(
                "INSERT OR IGNORE INTO channels (username, added_at) VALUES (?, ?)",
                (first.lstrip("@"), now()),
            )
            con.execute("INSERT INTO meta VALUES ('channels_seeded', '1')")
