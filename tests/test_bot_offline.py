"""Offline end-to-end test of the bot: fakes the Telegram API, drives a full client + staff flow.
Run from the project folder:  python -m tests.test_bot_offline
"""
import asyncio
import json
import os
import tempfile

os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["BOT_TOKEN"] = "123456:TEST"

from telegram import Update  # noqa: E402
from telegram.ext import ApplicationBuilder  # noqa: E402
from telegram.request import BaseRequest  # noqa: E402

from app import bot, db, seed  # noqa: E402

SENT = []
CLIENT, STAFF_CHAT, STAFF_USER = 5550001, -1009990001, 5550002
_mid = [1000]


class FakeRequest(BaseRequest):
    async def initialize(self): pass
    async def shutdown(self): pass
    @property
    def read_timeout(self): return 5

    async def do_request(self, url, method, request_data=None, **kw):
        api = url.rsplit("/", 1)[-1]
        params = request_data.parameters if request_data else {}
        SENT.append((api, params))
        _mid[0] += 1
        if api == "getMe":
            res = {"id": 1, "is_bot": True, "first_name": "Demo", "username": "demo_cashdesk_bot"}
        elif api in ("sendMessage", "editMessageText", "editMessageReplyMarkup", "copyMessage"):
            if api == "copyMessage":
                res = {"message_id": _mid[0]}
            else:
                chat = params.get("chat_id", STAFF_CHAT)
                res = {"message_id": params.get("message_id", _mid[0]), "date": 0,
                       "chat": {"id": int(chat), "type": "private" if int(chat) > 0 else "supergroup"},
                       "text": params.get("text", "")}
        else:
            res = True
        return 200, json.dumps({"ok": True, "result": res}).encode()


def upd(**kw):
    _mid[0] += 1
    return {"update_id": _mid[0], **kw}


def msg(chat_id, text, user_id=CLIENT, reply_to=None):
    m = {"message_id": _mid[0], "date": 0, "text": text,
         "chat": {"id": chat_id, "type": "private" if chat_id > 0 else "supergroup", "title": "Staff"},
         "from": {"id": user_id, "is_bot": False, "first_name": "Test", "username": f"u{user_id}"}}
    if text.startswith("/"):
        m["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
    if reply_to:
        m["reply_to_message"] = {"message_id": reply_to, "date": 0, "chat": m["chat"], "text": "x",
                                 "from": {"id": 1, "is_bot": True, "first_name": "Demo"}}
    return upd(message=m)


def cb(data, chat_id=CLIENT, user_id=CLIENT, message_id=1):
    return upd(callback_query={"id": str(_mid[0]), "chat_instance": "x", "data": data,
                               "from": {"id": user_id, "is_bot": False, "first_name": "Op", "username": "maria_ops"},
                               "message": {"message_id": message_id, "date": 0, "text": "x",
                                           "chat": {"id": chat_id, "type": "private" if chat_id > 0 else "supergroup"}}})


def last_text(chat=None):
    for api, p in reversed(SENT):
        if api in ("sendMessage", "editMessageText") and (chat is None or int(p.get("chat_id", 0)) == chat):
            return p.get("text")


async def main():
    db.init(); seed.seed_reference()
    app = ApplicationBuilder().token("123456:TEST").request(FakeRequest()).get_updates_request(FakeRequest()).build()
    bot.application = app
    for h in bot.build().handlers[0]:
        app.add_handler(h)
    await app.initialize()

    async def go(u):
        await app.process_update(Update.de_json(u, app.bot))

    await go(msg(STAFF_CHAT, "/bindstaff", STAFF_USER))
    assert db.staff_chat_id() == STAFF_CHAT, "bind staff"
    await go(msg(CLIENT, "/start"))
    assert "language" in last_text(CLIENT).lower()
    await go(cb("lang:ru"))
    assert "Добро пожаловать" in last_text(CLIENT)
    await go(msg(CLIENT, "🌐 Язык"))
    await go(cb("lang:en"))
    assert "Welcome" in last_text(CLIENT)
    # order flow
    await go(msg(CLIENT, bot.t("m_new", "en")))
    await go(cb("no:svc:cash_withdrawal"))
    await go(cb("no:reg:2"))  # Middle East
    await go(cb("no:cty:AE"))
    city = db.q1("SELECT id FROM cities WHERE name='Dubai'")["id"]
    await go(cb(f"no:city:{city}"))
    await go(cb("no:cur:AED"))
    await go(msg(CLIENT, "abc"))
    assert "number" in last_text(CLIENT)
    await go(msg(CLIENT, "11 000"))
    assert "confirm" in last_text(CLIENT).lower() and "ID verification" in last_text(CLIENT)
    await go(cb("no:ok:1"))
    o = db.q1("SELECT * FROM orders ORDER BY id DESC LIMIT 1")
    print("order:", o["code"], o["amount"], o["currency"], o["usd_value"], o["flags"])
    assert "kyc_required" in o["flags"]
    assert "NEW ORDER" in last_text(STAFF_CHAT)
    # staff tries to accept -> blocked by KYC
    await go(cb(f"o:{o['id']}:accept", STAFF_CHAT, STAFF_USER, o["staff_msg_id"]))
    assert db.get_order(o["id"])["status"] == "new", "kyc gate"
    # client verifies (simulate approval)
    client = db.q1("SELECT * FROM clients WHERE tg_id=?", (CLIENT,))
    await go(cb(f"k:{client['id']}:ok", STAFF_CHAT, STAFF_USER))
    assert db.get_order(o["id"])["flags"] == ""
    # assign, accept, rate, progress, complete
    await go(cb(f"o:{o['id']}:assign", STAFF_CHAT, STAFF_USER, o["staff_msg_id"]))
    await go(cb(f"oa:{o['id']}:2", STAFF_CHAT, STAFF_USER, o["staff_msg_id"]))
    await go(cb(f"o:{o['id']}:accept", STAFF_CHAT, STAFF_USER, o["staff_msg_id"]))
    assert db.get_order(o["id"])["status"] == "accepted"
    assert "accepted" in last_text(CLIENT)
    await go(msg(STAFF_CHAT, f"/rate {o['code']} 3.66", STAFF_USER))
    assert db.get_order(o["id"])["final_rate"] == 3.66
    await go(msg(STAFF_CHAT, "Courier at 15:00", STAFF_USER, reply_to=o["staff_msg_id"]))
    assert "Courier" in last_text(CLIENT)
    await go(msg(STAFF_CHAT, f"/meet {o['code']} 23:59 Marina Mall entrance", STAFF_USER))
    assert db.get_order(o["id"])["meet_place"] == "Marina Mall entrance" and "Marina Mall" in last_text(CLIENT)
    await go(cb(f"o:{o['id']}:progress", STAFF_CHAT, STAFF_USER, o["staff_msg_id"]))
    await go(cb(f"o:{o['id']}:complete", STAFF_CHAT, STAFF_USER, o["staff_msg_id"]))
    assert db.get_order(o["id"])["status"] == "completed"
    assert "How was your experience" in last_text(CLIENT), last_text(CLIENT)
    await go(cb(f"rv:{o['id']}:2"))
    assert "Low rating" in last_text(STAFF_CHAT)
    await go(msg(CLIENT, "Courier was late"))
    assert db.get_order(o["id"])["review"] == "Courier was late"
    # repeat order
    await go(msg(CLIENT, bot.t("m_my", "en")))
    await go(cb(f"rep:{o['id']}"))
    assert "confirm" in last_text(CLIENT).lower()
    await go(cb("no:ok:1"))
    assert db.q1("SELECT COUNT(*) n FROM orders")["n"] == 2
    # shifts
    await go(msg(STAFF_CHAT, "/shift", STAFF_USER))
    assert "on shift" in last_text(STAFF_CHAT)
    await go(msg(STAFF_CHAT, "/team", STAFF_USER))
    # stale order alert
    db.ex("UPDATE orders SET created_at=datetime('now','-30 minutes'), stale_alerted=0 WHERE status='new'")
    await bot.check_stale_orders()
    assert "waiting over" in last_text(STAFF_CHAT)
    # meeting reminder
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    soon = (datetime.now(ZoneInfo("UTC")) + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M")
    o2 = db.q1("SELECT id FROM orders WHERE status='new'")
    db.ex("UPDATE orders SET status='accepted', meet_time=?, meet_place='Lobby', meet_reminded=0 WHERE id=?", (soon, o2["id"]))
    await bot.check_meeting_reminders()
    assert "Reminder" in last_text(CLIENT), last_text(CLIENT)
    # referral
    await go(msg(CLIENT, bot.t("m_ref", "en")))
    assert "?start=ref_" in last_text(CLIENT)
    code = db.client_by_tg(CLIENT)["ref_code"]
    FRIEND = 5550009
    await go(msg(FRIEND, f"/start ref_{code}", FRIEND))
    assert db.client_by_tg(FRIEND)["ref_by"] == db.client_by_tg(CLIENT)["id"]
    # support relay
    await go(msg(CLIENT, "Hello, where is the office?"))
    t = db.q1("SELECT * FROM tickets ORDER BY id DESC LIMIT 1")
    assert t and "New ticket" in last_text(STAFF_CHAT)
    link = db.q1("SELECT msg_id FROM staff_links WHERE kind='ticket' AND ref_id=?", (t["id"],))["msg_id"]
    await go(msg(STAFF_CHAT, "We are at Marina Mall", STAFF_USER, reply_to=link))
    assert "Marina Mall" in last_text(CLIENT)
    await go(msg(CLIENT, "Thanks!"))
    assert db.q1("SELECT COUNT(*) n FROM ticket_messages WHERE ticket_id=?", (t["id"],))["n"] == 3
    await go(cb(f"t:{t['id']}:close", STAFF_CHAT, STAFF_USER))
    assert db.q1("SELECT status FROM tickets WHERE id=?", (t["id"],))["status"] == "closed"
    # locations + request
    await go(msg(CLIENT, bot.t("m_loc", "en")))
    await go(cb("loc:reg:0"))
    await go(cb("loc:req:0"))
    await go(msg(CLIENT, "Spain, Malaga"))
    assert db.q1("SELECT text FROM location_requests")["text"] == "Spain, Malaga"
    # rates, faq, my orders, stats
    for b in [bot.t(k, "en") for k in ("m_rates", "m_faq", "m_my", "m_kyc")]:
        await go(msg(CLIENT, b))
    await go(msg(STAFF_CHAT, "/stats", STAFF_USER))
    assert "Last 24 hours" in last_text(STAFF_CHAT)
    errors = [p for a, p in SENT if a == "sendMessage" and "error" in str(p.get("text", "")).lower()]
    print("API calls:", len(SENT), "· audit rows:", db.q1("SELECT COUNT(*) n FROM audit_log")["n"])
    print("ALL BOT FLOW CHECKS PASSED" if not errors else errors)
    await app.shutdown()


asyncio.run(main())
