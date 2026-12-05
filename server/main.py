"""Web server: serves the built app (dist/), a tiny JSON API, and runs the Telegram bot in the same process."""
import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from . import bot, config, db, orders
from .tgauth import validate_init_data

log = logging.getLogger("blago")


async def _ticker():
    while True:
        await asyncio.sleep(2)
        try:
            for prev, cur in orders.tick(db.get_kv("settings", {}) or {}):
                bot.schedule_notify(prev, cur)
        except Exception:  # keep the loop alive
            log.exception("tick failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await bot.start()
    except Exception:
        log.exception("Telegram bot failed to start; the web app keeps running")
    task = asyncio.create_task(_ticker())
    yield
    task.cancel()
    await bot.stop()


app = FastAPI(title="БЛАГООБМЕН demo", lifespan=lifespan, docs_url=None, redoc_url=None)


def _tg_user(init_data: str | None) -> dict | None:
    return validate_init_data(init_data or "", config.BOT_TOKEN) if init_data else None


@app.get("/api/health")
def health():
    return {"ok": True, "bot": bot.is_running(), "botUsername": bot.username(), "webappUrl": config.WEBAPP_URL}


@app.get("/api/state")
def state():
    return {"orders": db.list_orders(), "settings": db.get_kv("settings")}


@app.put("/api/orders/{order_id}")
async def put_order(order_id: str, request: Request, x_tg_init_data: str | None = Header(default=None)):
    order = await request.json()
    if not isinstance(order, dict) or order.get("id") != order_id:
        raise HTTPException(400, "bad order")
    existing = db.get_order(order_id)
    # Only trust Telegram identity that comes with valid initData.
    user = _tg_user(x_tg_init_data)
    if user:
        order["client"] = {"tgId": user.get("id"), "name": user.get("first_name"), "username": user.get("username"),
                           "lang": user.get("language_code"), "verified": True}
    elif existing and (existing.get("client") or {}).get("verified"):
        order["client"] = existing["client"]
    elif order.get("client"):
        order["client"] = {**order["client"], "verified": False}
    prev, cur = db.save_order(order)
    bot.schedule_notify(prev, cur)
    return {"ok": True}


@app.delete("/api/orders")
def clear_orders():
    db.clear_orders()
    return {"ok": True}


@app.put("/api/settings")
async def put_settings(request: Request):
    db.set_kv("settings", await request.json())
    return {"ok": True}


@app.post("/api/tg/auth")
async def tg_auth(request: Request):
    body = await request.json()
    user = _tg_user(body.get("initData"))
    if not user:
        return JSONResponse({"ok": False}, status_code=401)
    return {"ok": True, "user": user}


# ---- static app ----
@app.get("/{path:path}")
def spa(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    f = (config.WEB_DIR / path).resolve()
    if path and f.is_file() and config.WEB_DIR.resolve() in f.parents:
        headers = {"Cache-Control": "public, max-age=2592000, immutable"} if path.startswith("assets/") else {}
        headers["X-Robots-Tag"] = "noindex, nofollow"
        return FileResponse(f, headers=headers)
    index = config.WEB_DIR / "index.html"
    if not index.exists():
        return JSONResponse({"error": "frontend not built: run `npm run build`"}, status_code=503)
    return FileResponse(index, headers={"Cache-Control": "no-cache", "X-Robots-Tag": "noindex, nofollow"})
