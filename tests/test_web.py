"""Dashboard + Mini App checks without Telegram.  Run:  python -m tests.test_web"""
import hashlib
import hmac
import json
import os
import tempfile
import time
from urllib.parse import urlencode

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "web.db")
os.environ["BOT_TOKEN"] = ""
os.environ["LIVE_RATES"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app import bot, config, db, web  # noqa: E402


def signed_init_data(user: dict, token: str) -> str:
    pairs = {"auth_date": str(int(time.time())), "query_id": "AAE", "user": json.dumps(user)}
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)


def ok(r, what):
    assert r.status_code == 200, (what, r.status_code, r.text[:500])


with TestClient(web.app) as c:
    assert c.get("/", follow_redirects=False).status_code == 303
    r = c.post("/login", data={"username": "admin", "password": "wrong"})
    assert "Wrong username" in r.text
    ok(c.post("/login", data={"username": "admin", "password": config.ADMIN_PASSWORD}), "login")
    pages = ["/", "/orders", "/orders?status=open", "/orders?flag=kyc_required", "/orders.csv", "/orders/5",
             "/tickets", "/tickets/3", "/clients", "/clients/3", "/reviews", "/reviews?stars=5", "/locations",
             "/rates", "/team", "/audit", "/settings", "/users", "/api/counters"]
    for p in pages:
        ok(c.get(p), p)
    # actions
    ok(c.post("/orders/5/meet", data={"when": "2030-01-02T15:00", "place": "Lobby"}), "meet")
    assert db.get_order(5)["meet_place"] == "Lobby"
    ok(c.post("/rates", data={"live_EUR": "1", "markup_EUR": "2", "per_EUR": "0.9", "fee_EUR": "1.5"}), "rates")
    eur = db.q1("SELECT * FROM rates WHERE currency='EUR'")
    assert eur["mode"] == "live" and abs(eur["per_usdt"] - eur["market"] * 0.98) < 1e-6, dict(eur)
    r = c.post("/rates/refresh")  # no network in tests: must fail gracefully
    ok(r, "refresh")
    ok(c.post("/team/1/shift", headers={"referer": "/team"}), "shift")
    ok(c.post("/users", data={"username": "op1", "password": "password123", "role": "operator", "operator_id": "1"}),
       "add user")
    ok(c.post("/users", data={"username": "boss2", "password": "password123", "role": "manager", "tg_id": "777"}),
       "add mgr")
    ok(c.post("/settings/faq", data={"qru_1": "Тест?", "aru_1": "Да", "q_1": "Q1", "a_1": "A1"}), "faq")
    assert db.q1("SELECT question_ru FROM faq WHERE id=1")["question_ru"] == "Тест?"
    c.get("/logout")

    # operator role: allowed + forbidden
    ok(c.post("/login", data={"username": "op1", "password": "password123"}), "op login")
    ok(c.get("/orders"), "op orders")
    r = c.get("/users")
    assert "can&#39;t do that" in r.text or "can't do that" in r.text, "operator must not see users"
    r = c.post("/rates", data={"per_RUB": "1"})
    assert "can" in r.text and db.q1("SELECT per_usdt FROM rates WHERE currency='RUB'")["per_usdt"] != 1
    assert c.get("/orders.csv").headers["content-type"].startswith("text/html")
    ok(c.post("/team/1/shift", headers={"referer": "/team"}), "own shift")
    c.get("/logout")

    # 2FA: manager with tg_id gets a code from the bot
    sent = {}

    async def fake_send(tg_id, code, username):
        sent["code"] = code
        return True
    bot.application = object()  # pretend the bot is running
    orig = bot.send_login_code
    bot.send_login_code = fake_send
    r = c.post("/login", data={"username": "boss2", "password": "password123"})
    assert "6-digit code" in r.text and sent.get("code")
    r = c.post("/login/code", data={"code": "000000" if sent["code"] != "000000" else "111111"})
    assert "Wrong code" in r.text
    r = c.post("/login/code", data={"code": sent["code"]})
    ok(r, "2fa ok")
    assert "Overview" in r.text
    bot.application = None
    bot.send_login_code = orig
    c.get("/logout")

    # Mini App
    ok(c.get("/app"), "miniapp page")
    cat = c.get("/app/api/catalog?lang=ru").json()
    assert cat["services"][0]["name"] == "Выдача наличных" and len(cat["countries"]) > 50
    config.BOT_TOKEN = "123456:TEST"
    user = {"id": 4242, "first_name": "Mini", "username": "mini_user", "language_code": "ru"}
    init = signed_init_data(user, config.BOT_TOKEN)
    city = db.q1("SELECT id FROM cities WHERE name='Dubai'")["id"]
    r = c.post("/app/api/order", json={"initData": init, "service": "cash_withdrawal", "city": city,
                                       "currency": "AED", "amount": 1500})
    ok(r, "miniapp order")
    code = r.json()["code"]
    o = db.get_order_by_code(code)
    assert o["source"] == "webapp" and o["lang"] == "ru"
    r = c.post("/app/api/order", json={"initData": init.replace("Mini", "Evil"), "service": "cash_withdrawal",
                                       "city": city, "currency": "AED", "amount": 1})
    assert r.status_code == 401, "tampered initData must be rejected"
    r = c.post("/app/api/orders", json={"initData": init})
    assert r.json()["orders"][0]["code"] == code
    config.BOT_TOKEN = ""
print("ALL WEB CHECKS PASSED")
