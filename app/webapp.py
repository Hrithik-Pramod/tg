"""Telegram Mini App: an order form that opens inside Telegram (needs an https WEBAPP_URL).

Requests from the Mini App carry Telegram's signed `initData`; we verify the signature with the bot
token, so the order is tied to the real Telegram user without any login.
"""
import hashlib
import hmac
import json
import time
from pathlib import Path
from urllib.parse import parse_qsl

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from . import bot, config, db, i18n

router = APIRouter()
HERE = Path(__file__).parent


def verify_init_data(init_data: str, max_age: int = 24 * 3600) -> dict | None:
    """Return the Telegram user dict if init_data is genuine, else None."""
    if not init_data or not config.BOT_TOKEN:
        return None
    pairs = dict(parse_qsl(init_data, keep_blank_values=True))
    received = pairs.pop("hash", None)
    if not received:
        return None
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256).digest()
    calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calc, received):
        return None
    if max_age and time.time() - int(pairs.get("auth_date", 0)) > max_age:
        return None
    try:
        return json.loads(pairs.get("user", "{}"))
    except ValueError:
        return None


@router.get("/app", response_class=HTMLResponse)
async def app_page():
    return HTMLResponse((HERE / "templates" / "miniapp.html").read_text(encoding="utf-8"))


@router.get("/app/api/catalog")
async def catalog(lang: str = "en"):
    lang = lang if lang in i18n.LANGS else "en"
    countries = db.q("SELECT code, name, flag, region, currency FROM countries WHERE active=1 ORDER BY name")
    blocked = set(config.BLOCKED_COUNTRIES)
    cities = db.q("SELECT id, country_code, name FROM cities WHERE active=1 ORDER BY name")
    rates = {r["currency"]: {"per_usdt": r["per_usdt"], "fee": r["fee_pct"], "live": r["mode"] == "live"}
             for r in db.q("SELECT * FROM rates")}
    return {
        "brand": config.BRAND_NAME,
        "kyc_threshold": config.KYC_THRESHOLD_USD,
        "services": [{"code": k, "emoji": v[0], "name": i18n.svc(k, lang)} for k, v in db.SERVICES.items()],
        "regions": [{"key": r, "name": i18n.region(r, lang)} for r in bot.REGIONS],
        "countries": [dict(c) for c in countries if c["code"] not in blocked],
        "cities": [dict(c) for c in cities],
        "rates": rates,
    }


@router.post("/app/api/order")
async def app_order(request: Request):
    body = await request.json()
    user = verify_init_data(body.get("initData", ""))
    if not user:
        raise HTTPException(401, "Open this form from the Telegram bot.")
    c = db.upsert_client(int(user["id"]), user.get("username"),
                         " ".join(x for x in [user.get("first_name"), user.get("last_name")] if x),
                         "ru" if (user.get("language_code") or "").startswith("ru") else "en")
    if c["blocked"]:
        raise HTTPException(403, i18n.t("blocked", c["lang"]))
    try:
        service = body["service"]
        city = db.q1("SELECT ci.*, co.active ca FROM cities ci JOIN countries co ON co.code=ci.country_code "
                     "WHERE ci.id=? AND ci.active=1", (int(body["city"]),))
        currency = str(body["currency"]).upper()
        amount = float(body["amount"])
        assert service in db.SERVICES and city and city["ca"] and amount > 0
        assert city["country_code"] not in config.BLOCKED_COUNTRIES
        assert db.q1("SELECT 1 FROM rates WHERE currency=?", (currency,))
    except (KeyError, ValueError, TypeError, AssertionError):
        raise HTTPException(400, "Invalid order")
    o = db.create_order(c, service, city["country_code"], city["id"], amount, currency,
                        actor=db.client_label(c), source="webapp")
    lang = c["lang"] or "en"
    await bot.notify_client(c["tg_id"], i18n.t("order_created", lang, code=o["code"],
                                               summary=db.order_summary(o, lang)), html_mode=True)
    await bot.push_order_to_staff(o["id"])
    return JSONResponse({"ok": True, "code": o["code"], "flags": o["flags"]})


@router.post("/app/api/orders")
async def app_my_orders(request: Request):
    body = await request.json()
    user = verify_init_data(body.get("initData", ""))
    if not user:
        raise HTTPException(401, "Open this form from the Telegram bot.")
    c = db.client_by_tg(int(user["id"]))
    if not c:
        return {"orders": []}
    rows = db.q("""SELECT o.code, o.status, o.amount, o.currency, o.service, o.created_at, ci.name city, co.flag
                   FROM orders o LEFT JOIN cities ci ON ci.id=o.city_id LEFT JOIN countries co ON co.code=o.country_code
                   WHERE o.client_id=? ORDER BY o.id DESC LIMIT 20""", (c["id"],))
    lang = c["lang"] or "en"
    return {"orders": [{**dict(r), "status_label": i18n.STATUS_I18N[r["status"]][lang],
                        "service_label": i18n.svc(r["service"], lang)} for r in rows]}
