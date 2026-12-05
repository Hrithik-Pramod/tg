"""Telegram bot: client menu, order intake, support relay, locations, KYC, and the staff-group panel.

Built on python-telegram-bot v22 (async). The web dashboard imports the helper functions at the
bottom (notify_client, push_order_to_staff, ...) so actions taken in the dashboard reach Telegram too.
"""
import html
import logging
import re

from telegram import (InlineKeyboardButton as B, InlineKeyboardMarkup as KB, KeyboardButton,
                      ReplyKeyboardMarkup, Update)
from telegram.constants import ChatType, ParseMode
from telegram.error import TelegramError
from telegram.ext import (Application, ApplicationBuilder, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

from . import config, db

log = logging.getLogger("cashdesk.bot")

application: Application | None = None  # set by start_bot()

# ---------------------------------------------------------------- client menu

M_NEW, M_MY, M_SUP, M_LOC, M_RATES, M_KYC, M_FAQ = (
    "💱 New order", "📦 My orders", "💬 Support", "📍 Locations", "💹 Rates", "🪪 Verify ID", "❓ FAQ")
MENU = ReplyKeyboardMarkup(
    [[KeyboardButton(M_NEW), KeyboardButton(M_MY)],
     [KeyboardButton(M_SUP), KeyboardButton(M_LOC)],
     [KeyboardButton(M_RATES), KeyboardButton(M_KYC), KeyboardButton(M_FAQ)]],
    resize_keyboard=True)

REGIONS = ["Russia & CIS", "Europe", "Middle East", "Asia", "Americas"]
H = ParseMode.HTML


def e(s) -> str:
    return html.escape(str(s or ""))


def _client(update: Update):
    u = update.effective_user
    return db.upsert_client(u.id, u.username, u.full_name)


def _grid(buttons: list[B], cols: int = 2) -> list[list[B]]:
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    c = _client(update)
    ctx.user_data.clear()
    db.audit(db.client_label(c), "client.start", "client", c["id"])
    await update.message.reply_text(
        f"👋 Welcome to <b>{e(config.BRAND_NAME)}</b>!\n\n"
        "Cash withdrawals, cash ⇄ USDT exchange, bill payments and bank transfers in 60+ countries.\n\n"
        "Choose an option below, or just type your question and a manager will reply here.",
        reply_markup=MENU, parse_mode=H)


async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data.clear()
    await update.message.reply_text("Cancelled. What would you like to do?", reply_markup=MENU)


# ---------------------------------------------------------------- order intake

async def start_order(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    if c["blocked"]:
        await update.message.reply_text("Your account is on hold. Please contact support.")
        return
    ctx.user_data.clear()
    ctx.user_data["draft"] = {}
    btns = [B(f"{em} {name}", callback_data=f"no:svc:{code}") for code, (em, name) in db.SERVICES.items()]
    await update.message.reply_text("<b>New order · step 1/5</b>\nWhich service do you need?",
                                    reply_markup=KB(_grid(btns, 1)), parse_mode=H)


async def on_order_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    await qy.answer()
    _, step, val = qy.data.split(":", 2)
    d = ctx.user_data.setdefault("draft", {})

    if step == "svc":
        d.clear()
        d["service"] = val
        btns = [B(r, callback_data=f"no:reg:{i}") for i, r in enumerate(REGIONS)]
        await qy.edit_message_text("<b>New order · step 2/5</b>\nChoose a region:",
                                   reply_markup=KB(_grid(btns, 2)), parse_mode=H)
    elif step == "reg":
        region = REGIONS[int(val)]
        rows = db.q("SELECT * FROM countries WHERE region=? AND active=1 ORDER BY name", (region,))
        blocked = set(config.BLOCKED_COUNTRIES)
        btns = [B(f"{r['flag']} {r['name']}", callback_data=f"no:cty:{r['code']}") for r in rows
                if r["code"] not in blocked]
        kb = _grid(btns, 3) + [[B("⬅️ Back", callback_data=f"no:svc:{d.get('service', 'cash_withdrawal')}")]]
        await qy.edit_message_text(f"<b>New order · step 2/5</b>\n{e(region)}: choose a country",
                                   reply_markup=KB(kb), parse_mode=H)
    elif step == "cty":
        country = db.q1("SELECT * FROM countries WHERE code=?", (val,))
        d["country"] = val
        rows = db.q("SELECT * FROM cities WHERE country_code=? AND active=1 ORDER BY name", (val,))
        btns = [B(r["name"], callback_data=f"no:city:{r['id']}") for r in rows]
        kb = _grid(btns, 2) + [[B("⬅️ Back", callback_data=f"no:reg:{REGIONS.index(country['region'])}")]]
        await qy.edit_message_text(f"<b>New order · step 3/5</b>\n{country['flag']} {e(country['name'])}: "
                                   "choose a city", reply_markup=KB(kb), parse_mode=H)
    elif step == "city":
        city = db.q1("SELECT ci.*, co.currency FROM cities ci JOIN countries co ON co.code=ci.country_code "
                     "WHERE ci.id=?", (int(val),))
        d["city"] = city["id"]
        curs = []
        for cur in [city["currency"], "USD", "EUR", "USDT"]:
            if cur not in curs:
                curs.append(cur)
        btns = [B(cur, callback_data=f"no:cur:{cur}") for cur in curs]
        await qy.edit_message_text(f"<b>New order · step 4/5</b>\n📍 {e(city['name'])}\nWhich currency is the amount in?",
                                   reply_markup=KB([btns]), parse_mode=H)
    elif step == "cur":
        d["currency"] = val
        ctx.user_data["await"] = "amount"
        await qy.edit_message_text(f"<b>New order · step 5/5</b>\nType the amount in <b>{e(val)}</b> "
                                   "(numbers only, e.g. 1500):", parse_mode=H)
    elif step == "ok":
        await confirm_order(update, ctx)
    elif step == "x":
        ctx.user_data.clear()
        await qy.edit_message_text("Order cancelled.")


async def got_amount(update: Update, ctx: ContextTypes.DEFAULT_TYPE, text: str):
    raw = re.sub(r"[ ,_]", "", text)
    try:
        amount = float(raw)
        assert amount > 0
    except (ValueError, AssertionError):
        await update.message.reply_text("Please type a number, for example 1500.")
        return
    d = ctx.user_data["draft"]
    d["amount"] = amount
    ctx.user_data.pop("await", None)
    c = _client(update)
    rate, fee, usd = db.quote(d["currency"], amount)
    city = db.q1("SELECT ci.name, co.name cn, co.flag FROM cities ci JOIN countries co ON co.code=ci.country_code "
                 "WHERE ci.id=?", (d["city"],))
    em, sname = db.SERVICES[d["service"]]
    lines = [f"<b>Please confirm your order</b>",
             f"{em} {sname}",
             f"📍 {city['flag']} {e(city['cn'])}, {e(city['name'])}",
             f"💰 {db.fmt_amount(amount)} {e(d['currency'])}"]
    if rate:
        lines.append(f"📈 Indicative rate: {rate:g} {d['currency']}/USDT · fee {fee:g}% · ≈ ${db.fmt_amount(usd)}")
        lines.append("<i>Indicative only. Your operator confirms the final rate.</i>")
    flags = db.compliance_flags(c, d["country"], usd)
    if "kyc_required" in flags:
        lines.append(f"\n🪪 Amounts over ${config.KYC_THRESHOLD_USD:,.0f} need ID verification. "
                     "You can place the order now and upload your ID via 🪪 Verify ID.")
    if "over_limit" in flags:
        lines.append("\n⚠️ This order is above your daily limit and will be reviewed by a manager.")
    kb = KB([[B("✅ Confirm", callback_data="no:ok:1"), B("✖️ Cancel", callback_data="no:x:1")]])
    await update.message.reply_text("\n".join(lines), reply_markup=kb, parse_mode=H)


async def confirm_order(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    d = ctx.user_data.get("draft") or {}
    if not {"service", "country", "city", "currency", "amount"} <= d.keys():
        await qy.edit_message_text("This order expired. Tap 💱 New order to start again.")
        return
    c = _client(update)
    o = db.create_order(c, d["service"], d["country"], d["city"], d["amount"], d["currency"],
                        actor=db.client_label(c))
    ctx.user_data.clear()
    await qy.edit_message_text(
        f"🎫 Your order <b>{o['code']}</b> is registered.\n\n{db.order_summary(o)}\n\n"
        "An operator will pick it up shortly. You'll get an update here at every step.", parse_mode=H)
    await push_order_to_staff(o["id"])


async def my_orders(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    rows = db.q("SELECT id FROM orders WHERE client_id=? ORDER BY id DESC LIMIT 5", (c["id"],))
    if not rows:
        await update.message.reply_text("You have no orders yet. Tap 💱 New order to create one.")
        return
    parts = [db.order_summary(db.get_order(r["id"])) for r in rows]
    await update.message.reply_text("<b>Your latest orders</b>\n\n" + "\n\n".join(parts), parse_mode=H)


# ---------------------------------------------------------------- rates, faq, locations

async def show_rates(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    rows = db.q("SELECT * FROM rates WHERE currency IN ('USD','EUR','GBP','RUB','TRY','AED','THB','GEL','KZT',"
                "'CNY','PLN','CZK') ORDER BY currency")
    lines = [f"<code>{r['currency']:<4} {r['per_usdt']:>10g}</code>  fee {r['fee_pct']:g}%" for r in rows]
    await update.message.reply_text(
        "<b>💹 Indicative rates · per 1 USDT</b>\n" + "\n".join(lines) +
        "\n\n<i>Indicative only, the final rate is confirmed by an operator.</i>", parse_mode=H)


async def show_faq(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    rows = db.q("SELECT * FROM faq ORDER BY sort, id")
    text = "\n\n".join(f"<b>{e(r['question'])}</b>\n{e(r['answer'])}" for r in rows)
    await update.message.reply_text("<b>❓ FAQ</b>\n\n" + text, parse_mode=H)


async def show_locations(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    n_c = db.q1("SELECT COUNT(*) n FROM countries WHERE active=1")["n"]
    n_ci = db.q1("SELECT COUNT(*) n FROM cities WHERE active=1")["n"]
    btns = [B(r, callback_data=f"loc:reg:{i}") for i, r in enumerate(REGIONS)]
    kb = _grid(btns, 2) + [[B("➕ Request a new location", callback_data="loc:req:0")]]
    await update.message.reply_text(f"<b>📍 We work in {n_c} countries and {n_ci} cities.</b>\nChoose a region:",
                                    reply_markup=KB(kb), parse_mode=H)


async def on_loc_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    await qy.answer()
    _, step, val = qy.data.split(":", 2)
    if step == "reg":
        region = REGIONS[int(val)]
        rows = db.q("""SELECT co.flag, co.name, GROUP_CONCAT(ci.name, ', ') cities FROM countries co
                       JOIN cities ci ON ci.country_code=co.code AND ci.active=1
                       WHERE co.region=? AND co.active=1 GROUP BY co.code ORDER BY co.name""", (region,))
        text = f"<b>{e(region)}</b>\n" + "\n".join(f"{r['flag']} <b>{e(r['name'])}</b>: {e(r['cities'])}" for r in rows)
        kb = KB([[B("➕ Request a new location", callback_data="loc:req:0")]])
        await qy.edit_message_text(text, reply_markup=kb, parse_mode=H)
    elif step == "req":
        ctx.user_data["await"] = "location"
        await qy.message.reply_text("Type the country and city you'd like us to cover (e.g. <i>Spain, Malaga</i>):",
                                    parse_mode=H)


async def got_location_request(update: Update, ctx: ContextTypes.DEFAULT_TYPE, text: str):
    c = _client(update)
    ctx.user_data.pop("await", None)
    rid = db.ex("INSERT INTO location_requests(client_id,text,status,created_at) VALUES(?,?,?,?)",
                (c["id"], text[:200], "new", db.now()))
    db.audit(db.client_label(c), "location.request", "location_request", rid, text[:200])
    await update.message.reply_text("🙏 Thanks! We've noted your request and will let you know when it's available.",
                                    reply_markup=MENU)
    await send_staff(f"📍 <b>New location request</b> from {e(db.client_label(c))}:\n{e(text)}")


# ---------------------------------------------------------------- KYC

async def ask_kyc(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    status = {"verified": "✅ Verified", "pending": "⏳ Under review", "rejected": "⛔ Rejected, please upload again",
              "none": "Not verified"}[c["kyc_status"] or "none"]
    ctx.user_data["await"] = "kyc"
    await update.message.reply_text(
        f"<b>🪪 ID verification</b>\nStatus: {status}\n\n"
        f"Orders over ${config.KYC_THRESHOLD_USD:,.0f} need a verified ID.\n"
        "Send a clear photo of your passport or ID card now.\n\n"
        "<i>Demo note: your file is stored on the operator's server only and shown in the admin panel.</i>",
        parse_mode=H)


async def got_kyc(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    msg = update.message
    if msg.photo:
        f = await msg.photo[-1].get_file()
        ext = ".jpg"
    else:
        f = await msg.document.get_file()
        name = msg.document.file_name or "doc"
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ".bin"
    path = config.KYC_DIR / f"client{c['id']}_{msg.message_id}{ext}"
    await f.download_to_drive(path)
    db.ex("UPDATE clients SET kyc_status='pending', kyc_file=? WHERE id=?", (path.name, c["id"]))
    db.audit(db.client_label(c), "kyc.upload", "client", c["id"], path.name)
    ctx.user_data.pop("await", None)
    await msg.reply_text("📨 Thanks! Your document is under review. We'll notify you here.", reply_markup=MENU)
    chat = db.staff_chat_id()
    if chat and application:
        kb = KB([[B("✅ Approve", callback_data=f"k:{c['id']}:ok"), B("⛔ Reject", callback_data=f"k:{c['id']}:no")]])
        try:
            await msg.copy(chat_id=chat, caption=f"🪪 KYC upload from {e(db.client_label(c))} "
                           f"({e(c['full_name'])})", reply_markup=kb, parse_mode=H)
        except TelegramError as ex:
            log.warning("could not copy KYC to staff: %s", ex)


# ---------------------------------------------------------------- support relay

async def support_intro(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ctx.user_data["await"] = "support"
    await update.message.reply_text("💬 Type your question and a manager will answer right here.")


async def got_support_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE, text: str):
    c = _client(update)
    ctx.user_data.pop("await", None)
    t = db.open_ticket_for(c["id"])
    new = t is None
    if new:
        t = db.create_ticket(c["id"], text)
    db.add_ticket_message(t["id"], "client", db.client_label(c), text)
    if new:
        await update.message.reply_text(f"🎫 Ticket <b>{t['code']}</b> opened. A manager will reply shortly.",
                                        parse_mode=H)
    head = "🆕 <b>New ticket</b>" if new else "💬 <b>Ticket message</b>"
    kb = KB([[B("✔️ Close ticket", callback_data=f"t:{t['id']}:close")]])
    await send_staff(f"{head} {t['code']} · {e(db.client_label(c))}\n\n{e(text)}\n\n"
                     "<i>↩️ Reply to this message to answer the client.</i>",
                     link=("ticket", t["id"]), kb=kb)


# ---------------------------------------------------------------- private text router

async def on_private_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    routes = {M_NEW: start_order, M_MY: my_orders, M_SUP: support_intro, M_LOC: show_locations,
              M_RATES: show_rates, M_KYC: ask_kyc, M_FAQ: show_faq}
    if text in routes:
        ctx.user_data.pop("await", None)
        return await routes[text](update, ctx)
    waiting = ctx.user_data.get("await")
    if waiting == "amount":
        return await got_amount(update, ctx, text)
    if waiting == "location":
        return await got_location_request(update, ctx, text)
    # anything else is a support message: the client can simply chat with the bot
    return await got_support_message(update, ctx, text)


async def on_private_file(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if ctx.user_data.get("await") == "kyc":
        return await got_kyc(update, ctx)
    # treat other photos/files as support attachments
    c = _client(update)
    t = db.open_ticket_for(c["id"]) or db.create_ticket(c["id"], update.message.caption or "Attachment")
    db.add_ticket_message(t["id"], "client", db.client_label(c), "[attachment] " + (update.message.caption or ""))
    chat = db.staff_chat_id()
    if chat:
        try:
            m = await update.message.copy(chat_id=chat, caption=f"📎 {t['code']} · {db.client_label(c)}\n"
                                          f"{update.message.caption or ''}\n↩️ Reply to answer")
            db.link_staff_msg(m.message_id, "ticket", t["id"])
        except TelegramError as ex:
            log.warning("copy failed: %s", ex)
    await update.message.reply_text(f"📎 Sent to support (ticket {t['code']}).")


# ---------------------------------------------------------------- staff group

def staff_keyboard(o) -> KB | None:
    oid, st = o["id"], o["status"]
    if st == "new":
        rows = [[B("✅ Accept", callback_data=f"o:{oid}:accept"), B("👤 Assign", callback_data=f"o:{oid}:assign"),
                 B("⛔ Reject", callback_data=f"o:{oid}:reject")]]
    elif st == "accepted":
        rows = [[B("⏳ In progress", callback_data=f"o:{oid}:progress"),
                 B("🏁 Complete", callback_data=f"o:{oid}:complete")],
                [B("👤 Assign", callback_data=f"o:{oid}:assign"), B("✖️ Cancel", callback_data=f"o:{oid}:cancel")]]
    elif st == "in_progress":
        rows = [[B("🏁 Complete", callback_data=f"o:{oid}:complete"),
                 B("✖️ Cancel", callback_data=f"o:{oid}:cancel")]]
    else:
        return None
    return KB(rows)


def staff_order_text(o) -> str:
    flags = [f for f in (o["flags"] or "").split(",") if f]
    flag_txt = {"kyc_required": "🪪 KYC required", "review_country": "🔎 Compliance review",
                "over_limit": "⚠️ Over daily limit"}
    c = db.q1("SELECT * FROM clients WHERE id=?", (o["client_id"],))
    t = (f"{'🆕 NEW ORDER' if o['status'] == 'new' else '📦 ORDER'}\n{db.order_summary(o)}\n"
         f"👤 Client: {e(db.client_label(c))} · KYC: {e(c['kyc_status'] if c else '-')}")
    if flags:
        t += "\n" + " · ".join(flag_txt.get(f, f) for f in flags)
    t += "\n<i>↩️ Reply to message the client · /rate " + o["code"] + " 92.5 to fix the rate</i>"
    return t


async def push_order_to_staff(oid: int):
    """Post a new order to the staff group (or refresh it if already posted)."""
    o = db.get_order(oid)
    chat = db.staff_chat_id()
    if not (application and chat):
        return False
    try:
        if o["staff_msg_id"]:
            await application.bot.edit_message_text(chat_id=chat, message_id=o["staff_msg_id"],
                                                    text=staff_order_text(o), parse_mode=H,
                                                    reply_markup=staff_keyboard(o))
        else:
            m = await application.bot.send_message(chat, staff_order_text(o), parse_mode=H,
                                                   reply_markup=staff_keyboard(o))
            db.ex("UPDATE orders SET staff_msg_id=? WHERE id=?", (m.message_id, oid))
            db.link_staff_msg(m.message_id, "order", oid)
        return True
    except TelegramError as ex:
        if "not modified" not in str(ex):
            log.warning("staff push failed: %s", ex)
        return False


CLIENT_STATUS_MSG = {
    "accepted": "✅ Your order {code} was accepted by {op}. We'll be in touch shortly.",
    "in_progress": "⏳ Your order {code} is in progress.",
    "completed": "🏁 Your order {code} is completed. Thank you for choosing us!",
    "rejected": "⛔ Sorry, your order {code} could not be processed. Contact support for details.",
    "cancelled": "✖️ Your order {code} was cancelled.",
}


async def apply_status(oid: int, status: str, actor: str, note: str = "") -> tuple[bool, str]:
    """Shared by the bot buttons and the dashboard. Returns (ok, message)."""
    o = db.get_order(oid)
    if status in ("accepted", "in_progress", "completed") and "kyc_required" in (o["flags"] or "") \
            and o["kyc_status"] != "verified":
        return False, "Client must pass KYC before this order can proceed."
    db.set_order_status(oid, status, actor, note)
    if status == "accepted" and not o["operator_id"]:
        op = db.q1("SELECT id FROM operators WHERE name=? OR tg_username=?", (actor, actor.lstrip("@")))
        if op:
            db.ex("UPDATE orders SET operator_id=? WHERE id=?", (op["id"], oid))
    o = db.get_order(oid)
    msg = CLIENT_STATUS_MSG.get(status, "Order {code}: status {status}").format(
        code=o["code"], op=o["operator_name"] or "an operator", status=status)
    if note:
        msg += f"\nNote: {note}"
    await notify_client(o["tg_id"], msg)
    await push_order_to_staff(oid)
    return True, f"{o['code']} → {status}"


async def on_staff_order_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    actor = "@" + qy.from_user.username if qy.from_user.username else qy.from_user.full_name
    parts = qy.data.split(":")
    if parts[0] == "oa":  # assign to operator
        oid, opid = int(parts[1]), int(parts[2])
        db.assign_order(oid, opid, actor)
        o = db.get_order(oid)
        await qy.answer(f"Assigned to {o['operator_name']}")
        await push_order_to_staff(oid)
        return
    oid, act = int(parts[1]), parts[2]
    if act == "assign":
        ops = db.q("SELECT * FROM operators WHERE active=1 ORDER BY name")
        kb = _grid([B(op["name"], callback_data=f"oa:{oid}:{op['id']}") for op in ops], 2)
        kb.append([B("⬅️ Back", callback_data=f"o:{oid}:back")])
        await qy.answer()
        await qy.edit_message_reply_markup(KB(kb))
        return
    if act == "back":
        await qy.answer()
        await push_order_to_staff(oid)
        return
    status = {"accept": "accepted", "progress": "in_progress", "complete": "completed",
              "reject": "rejected", "cancel": "cancelled"}[act]
    ok, info = await apply_status(oid, status, actor)
    await qy.answer(info if ok else "⚠️ " + info, show_alert=not ok)


async def on_staff_kyc_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    _, cid, act = qy.data.split(":")
    actor = "@" + qy.from_user.username if qy.from_user.username else qy.from_user.full_name
    ok, info = await apply_kyc(int(cid), act == "ok", actor)
    await qy.answer(info)
    try:
        await qy.edit_message_caption((qy.message.caption or "") + f"\n\n{info} by {actor}")
    except TelegramError:
        pass


async def apply_kyc(cid: int, approve: bool, actor: str) -> tuple[bool, str]:
    status = "verified" if approve else "rejected"
    db.ex("UPDATE clients SET kyc_status=? WHERE id=?", (status, cid))
    db.audit(actor, "kyc." + status, "client", cid)
    c = db.q1("SELECT * FROM clients WHERE id=?", (cid,))
    if approve:
        # clear the kyc flag on this client's open orders
        for o in db.q("SELECT id, flags FROM orders WHERE client_id=? AND status IN ('new','accepted','in_progress')",
                      (cid,)):
            flags = ",".join(f for f in (o["flags"] or "").split(",") if f and f != "kyc_required")
            db.ex("UPDATE orders SET flags=? WHERE id=?", (flags, o["id"]))
            await push_order_to_staff(o["id"])
        await notify_client(c["tg_id"], "✅ Your ID is verified. Thank you!")
    else:
        await notify_client(c["tg_id"], "⛔ We couldn't verify your ID. Please send a clearer photo via 🪪 Verify ID.")
    return True, "KYC " + status


async def on_staff_ticket_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    _, tid, _act = qy.data.split(":")
    actor = "@" + qy.from_user.username if qy.from_user.username else qy.from_user.full_name
    await close_ticket(int(tid), actor)
    await qy.answer("Ticket closed")
    try:
        await qy.edit_message_reply_markup(None)
    except TelegramError:
        pass


async def close_ticket(tid: int, actor: str):
    t = db.q1("SELECT t.*, c.tg_id FROM tickets t JOIN clients c ON c.id=t.client_id WHERE t.id=?", (tid,))
    db.ex("UPDATE tickets SET status='closed', updated_at=? WHERE id=?", (db.now(), tid))
    db.audit(actor, "ticket.close", "ticket", t["code"])
    await notify_client(t["tg_id"], f"✔️ Ticket {t['code']} is closed. Write any time if you need more help.")


async def on_staff_reply(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Staff answer a client by replying to the bot's message in the staff group."""
    msg = update.message
    if msg.chat_id != db.staff_chat_id() or not msg.reply_to_message:
        return
    link = db.staff_link(msg.reply_to_message.message_id)
    if not link:
        return
    author = msg.from_user.full_name
    text = msg.text or ""
    if link["kind"] == "ticket":
        ok = await reply_ticket(link["ref_id"], author, text)
    else:
        o = db.get_order(link["ref_id"])
        ok = await notify_client(o["tg_id"], f"💬 <b>{o['code']}</b> · {e(author)}:\n{e(text)}", html_mode=True)
        db.ex("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
              (o["id"], o["status"], author, "Message to client: " + text[:200], db.now()))
    await msg.set_reaction("👍" if ok else "👎")


async def reply_ticket(tid: int, author: str, text: str) -> bool:
    t = db.q1("SELECT t.*, c.tg_id FROM tickets t JOIN clients c ON c.id=t.client_id WHERE t.id=?", (tid,))
    db.add_ticket_message(tid, "staff", author, text)
    db.audit(author, "ticket.reply", "ticket", t["code"], text[:120])
    return await notify_client(t["tg_id"], f"💬 <b>Support</b> ({t['code']}):\n{e(text)}", html_mode=True)


async def cmd_bindstaff(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type == ChatType.PRIVATE:
        await update.message.reply_text("Run /bindstaff inside your private staff group.")
        return
    db.set_setting("staff_chat_id", chat.id)
    db.audit(update.effective_user.full_name, "staff.bind", "chat", chat.id, chat.title or "")
    await update.message.reply_text(f"✅ This group is now the staff panel.\nChat id: <code>{chat.id}</code>\n"
                                    "New orders, tickets, KYC uploads and location requests will appear here.\n"
                                    "Commands: /stats · /rate ORD-1001 92.5 · /order ORD-1001", parse_mode=H)


async def cmd_rate(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != db.staff_chat_id():
        return
    try:
        code, rate = ctx.args[0], float(ctx.args[1].replace(",", "."))
    except (IndexError, ValueError):
        await update.message.reply_text("Usage: /rate ORD-1001 92.5")
        return
    o = db.get_order_by_code(code)
    if not o:
        await update.message.reply_text("Order not found.")
        return
    await set_final_rate(o["id"], rate, update.effective_user.full_name)
    await update.message.reply_text(f"🔒 Final rate for {o['code']} set to {rate:g}.")


async def set_final_rate(oid: int, rate: float, actor: str):
    o = db.get_order(oid)
    db.ex("UPDATE orders SET final_rate=?, updated_at=? WHERE id=?", (rate, db.now(), oid))
    db.ex("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
          (oid, o["status"], actor, f"Final rate set: {rate:g} {o['currency']}/USDT", db.now()))
    db.audit(actor, "order.rate", "order", o["code"], f"{rate:g}")
    await notify_client(o["tg_id"], f"🔒 Final rate for your order {o['code']}: {rate:g} {o['currency']}/USDT")
    await push_order_to_staff(oid)


async def cmd_order(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != db.staff_chat_id() or not ctx.args:
        return
    o = db.get_order_by_code(ctx.args[0])
    if not o:
        await update.message.reply_text("Order not found.")
        return
    await update.message.reply_text(staff_order_text(o), parse_mode=H, reply_markup=staff_keyboard(o))


def daily_summary_text() -> str:
    s = db.q1("""SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN status='completed' THEN usd_value END),0) vol,
                 SUM(status='new') new, SUM(status IN ('accepted','in_progress')) active,
                 SUM(status='completed') done FROM orders WHERE created_at >= datetime('now','-1 day')""")
    tickets = db.q1("SELECT COUNT(*) n FROM tickets WHERE status!='closed'")["n"]
    kyc = db.q1("SELECT COUNT(*) n FROM clients WHERE kyc_status='pending'")["n"]
    top = db.q("""SELECT co.flag, co.name, COUNT(*) n FROM orders o JOIN countries co ON co.code=o.country_code
                  WHERE o.created_at >= datetime('now','-1 day') GROUP BY co.code ORDER BY n DESC LIMIT 3""")
    top_txt = ", ".join(f"{r['flag']} {r['name']} ({r['n']})" for r in top) or "-"
    return (f"📊 <b>Last 24 hours</b>\nOrders: {s['n']} · new {s['new'] or 0} · active {s['active'] or 0} · "
            f"done {s['done'] or 0}\nCompleted volume: ${s['vol']:,.0f}\nOpen tickets: {tickets} · "
            f"KYC to review: {kyc}\nTop countries: {top_txt}")


async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != db.staff_chat_id():
        return
    await update.message.reply_text(daily_summary_text(), parse_mode=H)


# ---------------------------------------------------------------- helpers used by the dashboard

async def notify_client(tg_id, text: str, html_mode: bool = False) -> bool:
    """Send a message to a client. Sample clients have negative ids and are skipped."""
    if not application or not tg_id or tg_id < 0:
        return False
    try:
        await application.bot.send_message(tg_id, text, parse_mode=H if html_mode else None)
        return True
    except TelegramError as ex:
        log.warning("notify %s failed: %s", tg_id, ex)
        return False


async def send_staff(text: str, link: tuple[str, int] | None = None, kb: KB | None = None) -> bool:
    chat = db.staff_chat_id()
    if not (application and chat):
        return False
    try:
        m = await application.bot.send_message(chat, text, parse_mode=H, reply_markup=kb)
        if link:
            db.link_staff_msg(m.message_id, link[0], link[1])
        return True
    except TelegramError as ex:
        log.warning("staff send failed: %s", ex)
        return False


def is_running() -> bool:
    return application is not None


# ---------------------------------------------------------------- lifecycle

def build() -> Application:
    app = ApplicationBuilder().token(config.BOT_TOKEN).build()
    private = filters.ChatType.PRIVATE
    app.add_handler(CommandHandler(["start", "menu", "help"], cmd_start))
    app.add_handler(CommandHandler("cancel", cmd_cancel, filters=private))
    app.add_handler(CommandHandler("bindstaff", cmd_bindstaff))
    app.add_handler(CommandHandler("rate", cmd_rate))
    app.add_handler(CommandHandler("order", cmd_order))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CallbackQueryHandler(on_order_cb, pattern=r"^no:"))
    app.add_handler(CallbackQueryHandler(on_loc_cb, pattern=r"^loc:"))
    app.add_handler(CallbackQueryHandler(on_staff_order_cb, pattern=r"^oa?:"))
    app.add_handler(CallbackQueryHandler(on_staff_kyc_cb, pattern=r"^k:"))
    app.add_handler(CallbackQueryHandler(on_staff_ticket_cb, pattern=r"^t:"))
    app.add_handler(MessageHandler(private & filters.TEXT & ~filters.COMMAND, on_private_text))
    app.add_handler(MessageHandler(private & (filters.PHOTO | filters.Document.ALL), on_private_file))
    app.add_handler(MessageHandler(filters.ChatType.GROUPS & filters.REPLY & filters.TEXT & ~filters.COMMAND,
                                   on_staff_reply))
    app.add_error_handler(on_error)
    return app


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    log.exception("Bot error", exc_info=ctx.error)


async def start_bot():
    global application
    if not config.BOT_TOKEN:
        log.warning("BOT_TOKEN is not set: running the dashboard only (demo mode).")
        return
    app = build()
    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)
    application = app
    me = await app.bot.get_me()
    db.set_setting("bot_username", me.username)
    log.info("Bot @%s is running", me.username)


async def stop_bot():
    global application
    if application:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()
        application = None
