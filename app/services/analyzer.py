"""Motor de análise de texto: correspondência de produtos, extração de preço e sugestão de regras."""
import re
import unicodedata

FLEX = r"[\s\-]*"

PRICE_RE = re.compile(
    r"R\$\s*\d+(?:\.\d{3})*(?:,\d{2})?|(?<![\d.,])\d+(?:\.\d{3})*,\d{2}(?:\s*reais)?",
    re.I,
)
INSTALLMENT_RE = re.compile(r"\d+\s*x\s*(?:de\s*)?$", re.I)
URL_RE = re.compile(r"https?://[^\s<>]+", re.I)

STOPWORDS = set("""
a o as os um uma uns umas de da do das dos e ou em no na nos nas ao aos para pra por com sem que se
so ate mais menos muito hoje agora aqui ja vem veja corre corra aproveite aproveita confira garanta
r reais pix vista avista boleto cartao parcelado parcelas juros frete gratis gratuito entrega envio full
link cupom desconto off oferta ofertas promo promocao promocoes baixou baixa menor preco precos valor historico
imperdivel relampago black friday queima estoque unidades restam ultimas loja vendido vendedor oficial
amazon magalu magazine luiza mercado livre shopee kabum casas bahia americanas submarino aliexpress
novo nova lacrado original lancamento compre comprar clique acesse
""".split())

GENERIC = set("""console videogame video game smartphone celular telefone notebook laptop tablet fone headset tv
smart cor preto preta branco branca azul vermelho cinza prata dourado rosa verde edicao versao modelo kit
""".split())

MODIFIERS = {"pro", "max", "plus", "slim", "lite", "oled", "mini", "ultra", "fe", "digital", "neo"}
CAPACITY_RE = re.compile(r"\d+(gb|tb|mah|w|hz|l|ml|pol|polegadas|litros?)")


def normalize(text: str) -> str:
    """Minúsculas e sem acentos — permite comparar 'Película' com 'pelicula'."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c) and c not in "®™©")
    return text.lower()


def word_pattern(word: str) -> str:
    """'128gb' também casa '128 GB' e '128-gb': separa números de letras."""
    return FLEX.join(re.escape(chunk) for chunk in re.findall(r"\d+|\D+", word))


def split_terms(raw: str) -> list[str]:
    return [t.strip() for t in (raw or "").split(",") if t.strip()]


def term_regex(term: str) -> re.Pattern | None:
    """'switch 2/switch2' → casa qualquer alternativa com espaço ou hífen flexível."""
    alts = []
    for alt in term.split("/"):
        words = normalize(alt).split()
        if words:
            alts.append(FLEX.join(word_pattern(w) for w in words))
    if not alts:
        return None
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(alts) + r")(?![a-z0-9])")


def parse_price(raw: str) -> float | None:
    digits = re.sub(r"[^\d,]", "", raw).replace(",", ".")
    try:
        return float(digits)
    except ValueError:
        return None


def extract_price(text: str) -> tuple[str | None, float | None]:
    """Prefere o preço após 'por' e ignora parcelas ('10x de')."""
    text = text or ""
    candidates = []
    for m in PRICE_RE.finditer(text):
        before = text[max(0, m.start() - 15):m.start()]
        if INSTALLMENT_RE.search(before.strip()):
            continue
        candidates.append((m, "por" in normalize(before)))
    if not candidates:
        return None, None
    chosen = next((m for m, por in candidates if por), candidates[0][0])
    raw = chosen.group(0).strip()
    return raw, parse_price(raw)


def extract_purchase_link(text: str) -> str | None:
    for url in URL_RE.findall(text or ""):
        url = url.rstrip(").,;]")
        if "t.me/" not in url.lower():
            return url
    return None


def check_product(product: dict, norm_text: str, price_value: float | None) -> tuple[bool, str]:
    for term in split_terms(product["terms"]):
        rx = term_regex(term)
        if rx and not rx.search(norm_text):
            return False, f"falta “{term}”"
    for term in split_terms(product["exclude"]):
        rx = term_regex(term)
        if rx and rx.search(norm_text):
            return False, f"contém “{term}”"
    max_price = product.get("max_price")
    if max_price and price_value and price_value > max_price:
        formatted = f"R$ {max_price:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        return False, f"preço acima de {formatted}"
    return True, "corresponde"


def analyze(text: str, products: list | None = None) -> dict:
    if products is None:
        from ..models.product import list_products
        products = list_products(only_enabled=True)
    norm = normalize(text)
    price_raw, price_value = extract_price(text)
    details, matches = [], []
    for p in products:
        if not split_terms(p["terms"]):
            continue
        ok, reason = check_product(p, norm, price_value)
        details.append({"name": p["name"], "match": ok, "reason": reason})
        if ok:
            matches.append(p["name"])
    return {
        "matches": matches,
        "details": details,
        "price": price_raw,
        "price_value": price_value,
        "link": extract_purchase_link(text),
    }


def check_examples(rules: dict, examples: list) -> list[dict]:
    """Testa cada exemplo contra regras ainda não salvas."""
    from ..models.product import parse_max_price
    product = {
        "terms": rules.get("terms", ""),
        "exclude": rules.get("exclude", ""),
        "max_price": parse_max_price(rules.get("max_price")),
    }
    out = []
    for ex in examples:
        text = ex.get("text") or ""
        price_raw, price_value = extract_price(text)
        if split_terms(product["terms"]):
            ok, reason = check_product(product, normalize(text), price_value)
        else:
            ok, reason = False, "sem palavras obrigatórias"
        should = bool(ex.get("should_match", True))
        out.append({"match": ok, "reason": reason, "price": price_raw, "agrees": ok == should})
    return out


# --- Sugestão automática de regras ---

def _words(text: str) -> list[str]:
    norm = normalize(URL_RE.sub(" ", PRICE_RE.sub(" ", text or "")))
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", norm)


def _ngrams(text: str, nmax: int = 4) -> list[tuple]:
    segments, cur = [], []
    for w in _words(text):
        if w in STOPWORDS or CAPACITY_RE.fullmatch(w) or (len(w) < 2 and not w.isdigit()):
            if cur:
                segments.append(cur)
            cur = []
        else:
            cur.append(w)
    if cur:
        segments.append(cur)
    grams, pos = [], 0
    for seg in segments:
        for a in range(len(seg)):
            for n in range(1, nmax + 1):
                if a + n <= len(seg):
                    g = seg[a:a + n]
                    if not g[0].isdigit():
                        grams.append((" ".join(g), pos + a, g))
        pos += len(seg) + 1
    return grams


def _has_digit(g: list) -> bool:
    return any(re.search(r"\d", w) for w in g)


def suggest_rules(examples: list) -> dict:
    positives = [e["text"] for e in examples if e.get("should_match", True) and (e.get("text") or "").strip()]
    negatives = [e["text"] for e in examples if not e.get("should_match", True) and (e.get("text") or "").strip()]
    if not positives:
        raise ValueError("Adicione pelo menos um exemplo marcado como “Deve avisar”.")

    norm_pos = [normalize(t) for t in positives]

    def in_all(phrase: str) -> bool:
        rx = term_regex(phrase)
        return rx is not None and all(rx.search(n) for n in norm_pos)

    common = [(p, pos, g) for p, pos, g in _ngrams(positives[0]) if in_all(p)]
    terms = []

    models = [c for c in common if _has_digit(c[2]) and not (len(c[2]) == 1 and c[2][0].isdigit())]
    if models:
        best = min(models, key=lambda c: (len(c[2]), c[1]))
        terms.append(best[0])
        for p, _, g in common:
            if len(g) == 1 and p in MODIFIERS and p not in best[2] and p not in terms:
                terms.append(p)
    else:
        named = [c for c in common if not any(w in GENERIC for w in c[2])]
        if named:
            best = max(named, key=lambda c: (len(c[2]), -c[1]))
            terms.append(best[0])

    if not terms:
        raise ValueError(
            "Os exemplos de “Deve avisar” não têm palavras em comum. "
            "Se forem produtos diferentes, cadastre-os separadamente."
        )

    exclude = []
    for text in negatives:
        for w in _words(text):
            if (
                len(w) < 3
                or w.isdigit()
                or w in STOPWORDS
                or w in GENERIC
                or w in MODIFIERS
                or CAPACITY_RE.fullmatch(w)
            ):
                continue
            if not any(term_regex(w).search(n) for n in norm_pos):
                if w not in exclude:
                    exclude.append(w)
                break

    return {"terms": ", ".join(terms[:3]), "exclude_add": exclude[:6]}
