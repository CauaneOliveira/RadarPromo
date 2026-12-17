"""Rotas de produtos: CRUD, validação de exemplos e sugestão de regras."""
from aiohttp import web

from ...models.product import delete_product, list_products, save_product
from ...services.analyzer import analyze, check_examples, suggest_rules

routes = web.RouteTableDef()


@routes.get("/api/products")
async def products_list(_: web.Request) -> web.Response:
    products = list_products()
    for p in products:
        checks = check_examples(p, p["examples"])
        p["examples_failing"] = sum(1 for c in checks if not c["agrees"])
    return web.json_response(products)


@routes.post("/api/products")
async def products_create(request: web.Request) -> web.Response:
    save_product(await request.json())
    return web.json_response({"ok": True})


@routes.post("/api/products/check")
async def products_check(request: web.Request) -> web.Response:
    """Testa exemplos contra regras ainda não salvas (usado ao vivo no cadastro)."""
    data = await request.json()
    return web.json_response(check_examples(data.get("rules") or {}, data.get("examples") or []))


@routes.post("/api/products/suggest")
async def products_suggest(request: web.Request) -> web.Response:
    data = await request.json()
    return web.json_response(suggest_rules(data.get("examples") or []))


@routes.post("/api/messages/search")
async def messages_search(request: web.Request) -> web.Response:
    data = await request.json()
    monitor = request.app["monitor"]
    return web.json_response(await monitor.search_messages(data.get("q", "")))


@routes.put("/api/products/{id}")
async def products_update(request: web.Request) -> web.Response:
    save_product(await request.json(), int(request.match_info["id"]))
    return web.json_response({"ok": True})


@routes.delete("/api/products/{id}")
async def products_delete(request: web.Request) -> web.Response:
    delete_product(int(request.match_info["id"]))
    return web.json_response({"ok": True})
