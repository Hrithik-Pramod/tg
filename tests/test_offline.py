"""Offline checks (no Telegram network needed):  python -m tests.test_offline"""
import asyncio
import hashlib
import hmac
import json
import os
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urlencode

os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ["BOT_TOKEN"] = ""
os.environ["WEBAPP_URL"] = "https://demo.example.com"

from fastapi.testclient import TestClient  # noqa: E402

from server import bot, config, db, orders  # noqa: E402
from server.main import app  # noqa: E402
from server.tgauth import validate_init_data  # noqa: E402

TOKEN = "123456:TEST-token"


def make_init_data(user: dict, token: str = TOKEN) -> str:
    fields = {"auth_date": str(int(time.time())), "query_id": "AAE", "user": json.dumps(user, separators=(",", ":"))}
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def sample_order(oid="BLG-11111"):
    now = int(time.time() * 1000)
    return {"id": oid, "createdAt": now, "from": "USDTTRC20", "to": "SBERRUB", "amountFrom": 1500, "amountTo": 145090,
            "rate": 96.72, "usd": 1500, "tier": "silver", "tierBonus": 0.3, "contact": "@alex",
            "requisites": {"card": "2202 2000 0000 0000", "name": "Ivan Ivanov"}, "client": {"tgId": 999, "username": "spoof"},
            "status": "awaiting_payment", "history": [], "source": "tg"}


def main():
    user = {"id": 42, "first_name": "Alex", "username": "alex_demo", "language_code": "en"}
    good = make_init_data(user)
    assert validate_init_data(good, TOKEN)["id"] == 42
    assert validate_init_data(good, "999:other") is None
    assert validate_init_data(good.replace("alex_demo", "hacker"), TOKEN) is None
    print("✓ initData validation")

    c = TestClient(app)
    assert c.get("/api/health").json()["ok"]
    # unverified client info is marked unverified
    o = sample_order()
    assert c.put(f"/api/orders/{o['id']}", json=o).status_code == 200
    assert db.get_order(o["id"])["client"]["verified"] is False
    # verified via initData header
    config.BOT_TOKEN = TOKEN
    o2 = sample_order("BLG-22222")
    c.put(f"/api/orders/{o2['id']}", json=o2, headers={"X-Tg-Init-Data": good})
    cl = db.get_order("BLG-22222")["client"]
    assert cl["verified"] and cl["tgId"] == 42, cl
    assert c.post("/api/tg/auth", json={"initData": good}).json()["user"]["id"] == 42
    assert c.post("/api/tg/auth", json={"initData": "x=1&hash=00"}).status_code == 401
    st = c.get("/api/state").json()
    assert len(st["orders"]) == 2
    c.put("/api/settings", json={"markup": 2.0, "autopilot": True})
    assert c.get("/api/state").json()["settings"]["markup"] == 2.0
    print("✓ API: orders, settings, verified Telegram client")

    # server-side actions (bot buttons)
    prev, cur = orders.apply("BLG-22222", "paid")
    assert cur["status"] == "checking" and cur["aml"]["level"] == "low"
    prev, cur = orders.apply("BLG-22222", "approve")
    assert cur["status"] == "payout_sent" and cur["txid"].startswith("DEMO-")
    assert orders.apply("BLG-22222", "flag")[1] is None  # not allowed after payout
    o3 = db.get_order("BLG-22222"); o3["payoutAt"] -= 6000; db.save_order(o3)
    changed = orders.tick({"autopilot": False})
    assert any(c_[1]["status"] == "completed" for c_ in changed)
    _, f = orders.apply("BLG-11111", "flag")
    assert f["status"] == "flagged" and f["aml"]["level"] == "high"
    print("✓ order actions + background completion")

    # bot texts / keyboards / notifications with a fake Telegram
    assert "USDT" in bot.rates_text("ru") and "RUB" in bot.rates_text("en")
    assert "#BLG-22222" in bot.my_orders_text(42, "en")
    assert "#BLG-11111" in bot.staff_text(db.get_order("BLG-11111"))
    kb = bot.staff_keyboard(db.get_order("BLG-11111"))
    assert [b.callback_data for b in kb.inline_keyboard[0]] == ["op:unflag:BLG-11111", "op:cancel:BLG-11111"]
    assert bot.open_button("ru").web_app.url == "https://demo.example.com/#tg"

    fake = SimpleNamespace(send_message=AsyncMock(return_value=SimpleNamespace(message_id=77)), edit_message_text=AsyncMock())
    bot._app = SimpleNamespace(bot=fake)
    db.set_kv("staff_chat_id", -100123)
    o4 = sample_order("BLG-33333")
    c.put(f"/api/orders/{o4['id']}", json=o4, headers={"X-Tg-Init-Data": good})
    asyncio.run(bot.notify(None, db.get_order("BLG-33333")))
    chats = [call.args[0] for call in fake.send_message.call_args_list]
    assert -100123 in chats and 42 in chats, chats  # staff group + verified client DM
    prev, cur = orders.apply("BLG-33333", "approve")
    asyncio.run(bot.notify(prev, cur))
    assert fake.edit_message_text.await_count >= 1  # staff card edited in place
    # unverified client never gets DMs
    fake.send_message.reset_mock()
    o5 = db.get_order("BLG-11111")
    asyncio.run(bot.notify(None, o5))
    assert 999 not in [call.args[0] for call in fake.send_message.call_args_list]
    print("✓ bot: rates, my orders, staff card + buttons, client DMs")

    # /start handler
    upd = SimpleNamespace(effective_user=SimpleNamespace(first_name="Alex", language_code="en", id=42),
                          effective_message=SimpleNamespace(reply_text=AsyncMock()))
    asyncio.run(bot.cmd_start(upd, None))
    args, kwargs = upd.effective_message.reply_text.call_args
    assert "kindest" in args[0] and kwargs["reply_markup"].inline_keyboard[0][0].web_app
    print("✓ /start with Mini App button")

    # SPA served
    r = c.get("/")
    assert r.status_code in (200, 503)
    print("✓ static app route", r.status_code)
    print("\nAll offline checks passed.")


if __name__ == "__main__":
    main()
