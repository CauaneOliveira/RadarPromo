"""Operações CRUD para produtos monitorados."""
from ..database import db, now


def parse_max_price(value) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return float(str(value).replace(".", "").replace(",", "."))


def list_products(only_enabled: bool = False) -> list[dict]:
    with db() as con:
        sql = (
            "SELECT * FROM products"
            + (" WHERE enabled=1" if only_enabled else "")
            + " ORDER BY id"
        )
        products = [dict(r) for r in con.execute(sql)]
        examples: dict = {}
        for r in con.execute(
            "SELECT id, product_id, text, should_match FROM product_examples ORDER BY id"
        ):
            examples.setdefault(r["product_id"], []).append(
                {"id": r["id"], "text": r["text"], "should_match": bool(r["should_match"])}
            )
    for p in products:
        p["examples"] = examples.get(p["id"], [])
    return products


def save_product(data: dict, product_id: int | None = None) -> int:
    from ..services.analyzer import split_terms

    name = (data.get("name") or "").strip()
    terms = (data.get("terms") or "").strip()
    if not name or not split_terms(terms):
        raise ValueError("Informe o nome e pelo menos uma palavra obrigatória.")
    max_price = parse_max_price(data.get("max_price"))
    example = (data.get("example") or "").strip()
    enabled = 1 if data.get("enabled", True) else 0
    values = (name, terms, (data.get("exclude") or "").strip(), max_price, example, enabled)

    with db() as con:
        if product_id:
            con.execute(
                "UPDATE products SET name=?, terms=?, exclude=?, max_price=?, example=?, enabled=? WHERE id=?",
                values + (product_id,),
            )
        else:
            product_id = con.execute(
                "INSERT INTO products (name, terms, exclude, max_price, example, enabled) VALUES (?, ?, ?, ?, ?, ?)",
                values,
            ).lastrowid

        if "examples" in data:
            con.execute("DELETE FROM product_examples WHERE product_id=?", (product_id,))
            for ex in data["examples"] or []:
                text = (ex.get("text") or "").strip()
                if text:
                    con.execute(
                        "INSERT INTO product_examples (product_id, text, should_match, created_at) VALUES (?, ?, ?, ?)",
                        (product_id, text[:4000], 1 if ex.get("should_match", True) else 0, now()),
                    )
    return product_id


def delete_product(product_id: int) -> None:
    with db() as con:
        con.execute("DELETE FROM product_examples WHERE product_id=?", (product_id,))
        con.execute("DELETE FROM products WHERE id=?", (product_id,))
