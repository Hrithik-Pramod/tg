"""Telegram bot: client menu (EN/RU), order intake, Mini App, support relay, locations, KYC, reviews,
referrals, and the staff-group panel. Also runs the background jobs (stale-order alerts, meeting
reminders, live rates).

Built on python-telegram-bot v22 (async). The web dashboard imports the helper functions
(notify_client, push_order_to_staff, apply_status, ...) so dashboard actions reach Telegram too.
"""
import asyncio
import html
import logging
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from telegram import (InlineKeyboardButton as B, InlineKeyboardMarkup as KB, KeyboardButton,
                      MenuButtonWebApp, ReplyKeyboardMarkup, Update, WebAppInfo)
from telegram.constants import ChatType, ParseMode
from telegram.error import TelegramError
from telegram.ext import (Application, ApplicationBuilder, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)

from . import config, db, i18n, rates
from .i18n import t

log = logging.getLogger("cashdesk.bot")

application: Application | None = None  # set by start_bot()
_bg_task: asyncio.Task | None = None

REGIONS = ["Russia & CIS", "Europe", "Middle East", "Asia", "Americas"]
H = ParseMode.HTML
STARS = "⭐"


def e(s) -> str:
    return html.escape(str(s or ""))


def _client(update: Update):
    u = update.effective_user
    lang = "ru" if (u.language_code or "").startswith(("ru", "uk", "be", "kk")) else "en"
    return db.upsert_client(u.id, u.username, u.full_name, lang)


def L(c) -> str:
    return (c["lang"] if c and c["lang"] in i18n.LANGS else "en")


def _grid(buttons: list[B], cols: int = 2) -> list[list[B]]:
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


def webapp_ok() -> bool:
    return config.WEBAPP_URL.startswith("https://")


def menu(lang: str) -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(t("m_new", lang)), KeyboardButton(t("m_my", lang))]]
    if webapp_ok():
        rows.insert(0, [KeyboardButton(t("m_app", lang), web_app=WebAppInfo(f"{config.WEBAPP_URL}/app?lang={lang}"))])
    rows += [[KeyboardButton(t("m_sup", lang)), KeyboardButton(t("m_loc", lang))],
             [KeyboardButton(t("m_rates", lang)), KeyboardButton(t("m_kyc", lang)), KeyboardButton(t("m_faq", lang))],
             [KeyboardButton(t("m_ref", lang)), KeyboardButton(t("m_lang", lang))]]
    return ReplyKeyboardMarkup(rows, resize_keyboard=True)


# ---------------------------------------------------------------- start, language, referrals

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.type != ChatType.PRIVATE:
        return
    existed = db.client_by_tg(update.effective_user.id) is not None
    c = _client(update)
    ctx.user_data.clear()
    arg = ctx.args[0] if ctx.args else ""
    if arg.startswith("ref_") and not existed:
        ref = db.q1("SELECT * FROM clients WHERE ref_code=? AND id!=?", (arg[4:], c["id"]))
        if ref:
            db.ex("UPDATE clients SET ref_by=? WHERE id=?", (ref["id"], c["id"]))
            db.audit(db.client_label(c), "referral.join", "client", c["id"], f"invited by {db.client_label(ref)}")
            await update.message.reply_text(t("ref_welcome", L(c)))
            await notify_client(ref["tg_id"], "🎁 " + ("Ваш друг присоединился по вашей ссылке!" if L(ref) == "ru"
                                                       else "A friend joined with your invite link!"))
    db.audit(db.client_label(c), "client.start", "client", c["id"])
    if not existed:
        kb = KB([[B(name, callback_data=f"lang:{code}") for code, name in i18n.LANGS.items()]])
        await update.message.reply_text(t("choose_lang", L(c)) + " / " + t("choose_lang", "en" if L(c) == "ru" else "ru"),
                                        reply_markup=kb)
        return
    await send_welcome(update.message, c)


async def send_welcome(message, c):
    await message.reply_text(t("welcome", L(c), brand=e(config.BRAND_NAME)), reply_markup=menu(L(c)), parse_mode=H)


async def ask_language(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    kb = KB([[B(name, callback_data=f"lang:{code}") for code, name in i18n.LANGS.items()]])
    await update.message.reply_text(t("choose_lang", L(c)), reply_markup=kb)


async def on_lang_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    await qy.answer()
    lang = qy.data.split(":")[1]
    c = _client(update)
    db.ex("UPDATE clients SET lang=? WHERE id=?", (lang, c["id"]))
    c = db.client_by_tg(c["tg_id"])
    await qy.edit_message_text(t("lang_set", lang))
    await send_welcome(qy.message, c)


async def cmd_cancel(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    ctx.user_data.clear()
    await update.message.reply_text(t("cancelled", L(c)), reply_markup=menu(L(c)))


async def cmd_myid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Your Telegram id: <code>{update.effective_user.id}</code>\n"
                                    "Paste it into the dashboard (Users page) to turn on login codes.", parse_mode=H)


async def show_referral(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    if not c["ref_code"]:
        import secrets
        db.ex("UPDATE clients SET ref_code=? WHERE id=?", (secrets.token_hex(4), c["id"]))
        c = db.client_by_tg(c["tg_id"])
    username = db.setting("bot_username") or "your_bot"
    link = f"https://t.me/{username}?start=ref_{c['ref_code']}"
    n = db.q1("SELECT COUNT(*) n FROM clients WHERE ref_by=?", (c["id"],))["n"]
    m = db.q1("SELECT COUNT(*) n FROM orders o JOIN clients x ON x.id=o.client_id WHERE x.ref_by=? "
              "AND o.status='completed'", (c["id"],))["n"]
    await update.message.reply_text(t("ref_text", L(c), bonus=e(config.REFERRAL_BONUS_TEXT), link=link, n=n, m=m),
                                    parse_mode=H, disable_web_page_preview=True)


async def open_app(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    if not webapp_ok():
        return await start_order(update, ctx)
    kb = KB([[B(t("app_btn", L(c)), web_app=WebAppInfo(f"{config.WEBAPP_URL}/app?lang={L(c)}"))]])
    await update.message.reply_text(t("app_hint", L(c)), reply_markup=kb)


# ---------------------------------------------------------------- order intake

async def start_order(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    if c["blocked"]:
        await update.message.reply_text(t("blocked", L(c)))
        return
    ctx.user_data.clear()
    ctx.user_data["draft"] = {}
    btns = [B(f"{em} {i18n.svc(code, L(c))}", callback_data=f"no:svc:{code}") for code, (em, _) in db.SERVICES.items()]
    await update.message.reply_text(t("step_svc", L(c)), reply_markup=KB(_grid(btns, 1)), parse_mode=H)


async def on_order_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    await qy.answer()
    _, step, val = qy.data.split(":", 2)
    d = ctx.user_data.setdefault("draft", {})
    c = _client(update)
    lang = L(c)

    if step == "svc":
        d.clear()
        d["service"] = val
        btns = [B(i18n.region(r, lang), callback_data=f"no:reg:{i}") for i, r in enumerate(REGIONS)]
        await qy.edit_message_text(t("step_reg", lang), reply_markup=KB(_grid(btns, 2)), parse_mode=H)
    elif step == "reg":
        region = REGIONS[int(val)]
        rows = db.q("SELECT * FROM countries WHERE region=? AND active=1 ORDER BY name", (region,))
        blocked = set(config.BLOCKED_COUNTRIES)
        btns = [B(f"{r['flag']} {r['name']}", callback_data=f"no:cty:{r['code']}") for r in rows
                if r["code"] not in blocked]
        kb = _grid(btns, 3) + [[B(t("back", lang), callback_data=f"no:svc:{d.get('service', 'cash_withdrawal')}")]]
        await qy.edit_message_text(t("step_cty", lang, region=e(i18n.region(region, lang))),
                                   reply_markup=KB(kb), parse_mode=H)
    elif step == "cty":
        country = db.q1("SELECT * FROM countries WHERE code=?", (val,))
        d["country"] = val
        rows = db.q("SELECT * FROM cities WHERE country_code=? AND active=1 ORDER BY name", (val,))
        btns = [B(r["name"], callback_data=f"no:city:{r['id']}") for r in rows]
        kb = _grid(btns, 2) + [[B(t("back", lang), callback_data=f"no:reg:{REGIONS.index(country['region'])}")]]
        await qy.edit_message_text(t("step_city", lang, country=f"{country['flag']} {e(country['name'])}"),
                                   reply_markup=KB(kb), parse_mode=H)
    elif step == "city":
        city = db.q1("SELECT ci.*, co.currency FROM cities ci JOIN countries co ON co.code=ci.country_code "
                     "WHERE ci.id=?", (int(val),))
        d["city"] = city["id"]
        d["country"] = city["country_code"]
        curs = []
        for cur in [city["currency"], "USD", "EUR", "USDT"]:
            if cur not in curs:
                curs.append(cur)
        btns = [B(cur, callback_data=f"no:cur:{cur}") for cur in curs]
        await qy.edit_message_text(t("step_cur", lang, city=e(city["name"])), reply_markup=KB([btns]), parse_mode=H)
    elif step == "cur":
        d["currency"] = val
        ctx.user_data["await"] = "amount"
        await qy.edit_message_text(t("step_amt", lang, cur=e(val)), parse_mode=H)
    elif step == "ok":
        await confirm_order(update, ctx)
    elif step == "x":
        ctx.user_data.clear()
        await qy.edit_message_text(t("order_cancelled", lang))


def _confirm_text(c, d) -> str:
    lang = L(c)
    rate, fee, usd = db.quote(d["currency"], d["amount"])
    city = db.q1("SELECT ci.name, co.name cn, co.flag FROM cities ci JOIN countries co ON co.code=ci.country_code "
                 "WHERE ci.id=?", (d["city"],))
    em = db.SERVICES[d["service"]][0]
    lines = [t("confirm_title", lang), f"{em} {i18n.svc(d['service'], lang)}",
             f"📍 {city['flag']} {e(city['cn'])}, {e(city['name'])}",
             f"💰 {db.fmt_amount(d['amount'])} {e(d['currency'])}"]
    if rate:
        lines.append(t("indicative", lang, rate=f"{rate:g}", cur=d["currency"], fee=f"{fee:g}", usd=db.fmt_amount(usd)))
        lines.append(t("indicative_note", lang))
    flags = db.compliance_flags(c, d["country"], usd)
    if "kyc_required" in flags:
        lines.append(t("kyc_hint", lang, limit=f"{config.KYC_THRESHOLD_USD:,.0f}"))
    if "over_limit" in flags:
        lines.append(t("over_limit", lang))
    return "\n".join(lines)


def _confirm_kb(lang):
    return KB([[B(t("confirm", lang), callback_data="no:ok:1"), B(t("cancel", lang), callback_data="no:x:1")]])


async def got_amount(update: Update, ctx: ContextTypes.DEFAULT_TYPE, text: str):
    c = _client(update)
    raw = re.sub(r"[ ,_]", "", text)
    try:
        amount = float(raw)
        assert amount > 0
    except (ValueError, AssertionError):
        await update.message.reply_text(t("need_number", L(c)))
        return
    d = ctx.user_data["draft"]
    d["amount"] = amount
    ctx.user_data.pop("await", None)
    await update.message.reply_text(_confirm_text(c, d), reply_markup=_confirm_kb(L(c)), parse_mode=H)


async def confirm_order(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    c = _client(update)
    d = ctx.user_data.get("draft") or {}
    if not {"service", "country", "city", "currency", "amount"} <= d.keys():
        await qy.edit_message_text(t("order_expired", L(c)))
        return
    o = db.create_order(c, d["service"], d["country"], d["city"], d["amount"], d["currency"],
                        actor=db.client_label(c))
    ctx.user_data.clear()
    await qy.edit_message_text(t("order_created", L(c), code=o["code"], summary=db.order_summary(o, L(c))),
                               parse_mode=H)
    await push_order_to_staff(o["id"])


async def my_orders(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    rows = db.q("SELECT id FROM orders WHERE client_id=? ORDER BY id DESC LIMIT 5", (c["id"],))
    if not rows:
        await update.message.reply_text(t("no_orders", L(c)))
        return
    orders = [db.get_order(r["id"]) for r in rows]
    parts = [db.order_summary(o, L(c)) for o in orders]
    done = [o for o in orders if o["status"] == "completed"][:3]
    kb = KB([[B(t("repeat", L(c), code=o["code"]), callback_data=f"rep:{o['id']}")] for o in done]) if done else None
    await update.message.reply_text(t("my_orders", L(c)) + "\n\n" + "\n\n".join(parts), parse_mode=H, reply_markup=kb)


async def on_repeat_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """One tap to re-order the same service, city, currency and amount."""
    qy = update.callback_query
    await qy.answer()
    c = _client(update)
    o = db.get_order(int(qy.data.split(":")[1]))
    if not o or o["client_id"] != c["id"]:
        return
    city = db.q1("SELECT ci.active a, co.active b FROM cities ci JOIN countries co ON co.code=ci.country_code "
                 "WHERE ci.id=?", (o["city_id"],))
    if not city or not (city["a"] and city["b"]):
        await qy.message.reply_text(t("repeat_unavailable", L(c)))
        return
    ctx.user_data.clear()
    ctx.user_data["draft"] = {"service": o["service"], "country": o["country_code"], "city": o["city_id"],
                              "currency": o["currency"], "amount": o["amount"]}
    await qy.message.reply_text(_confirm_text(c, ctx.user_data["draft"]), reply_markup=_confirm_kb(L(c)), parse_mode=H)


# ---------------------------------------------------------------- rates, faq, locations

async def show_rates(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    rows = db.q("SELECT * FROM rates WHERE currency IN ('USD','EUR','GBP','RUB','TRY','AED','THB','GEL','KZT',"
                "'CNY','PLN','CZK') ORDER BY currency")
    lines = [f"<code>{r['currency']:<4} {r['per_usdt']:>10g}</code>  {t('fee', L(c))} {r['fee_pct']:g}%"
             + (" · live" if r["mode"] == "live" else "") for r in rows]
    await update.message.reply_text(t("rates_title", L(c)) + "\n" + "\n".join(lines) + "\n\n" + t("rates_note", L(c)),
                                    parse_mode=H)


async def show_faq(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    ru = L(c) == "ru"
    rows = db.q("SELECT * FROM faq ORDER BY sort, id")
    text = "\n\n".join(f"<b>{e((r['question_ru'] if ru and r['question_ru'] else r['question']))}</b>\n"
                       f"{e((r['answer_ru'] if ru and r['answer_ru'] else r['answer']))}" for r in rows)
    await update.message.reply_text(f"<b>{t('m_faq', L(c))}</b>\n\n" + text, parse_mode=H)


async def show_locations(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    n_c = db.q1("SELECT COUNT(*) n FROM countries WHERE active=1")["n"]
    n_ci = db.q1("SELECT COUNT(*) n FROM cities WHERE active=1")["n"]
    btns = [B(i18n.region(r, L(c)), callback_data=f"loc:reg:{i}") for i, r in enumerate(REGIONS)]
    kb = _grid(btns, 2) + [[B(t("loc_request_btn", L(c)), callback_data="loc:req:0")]]
    await update.message.reply_text(t("loc_title", L(c), n=n_c, m=n_ci), reply_markup=KB(kb), parse_mode=H)


async def on_loc_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    await qy.answer()
    c = _client(update)
    _, step, val = qy.data.split(":", 2)
    if step == "reg":
        region = REGIONS[int(val)]
        rows = db.q("""SELECT co.flag, co.name, GROUP_CONCAT(ci.name, ', ') cities FROM countries co
                       JOIN cities ci ON ci.country_code=co.code AND ci.active=1
                       WHERE co.region=? AND co.active=1 GROUP BY co.code ORDER BY co.name""", (region,))
        text = f"<b>{e(i18n.region(region, L(c)))}</b>\n" + "\n".join(
            f"{r['flag']} <b>{e(r['name'])}</b>: {e(r['cities'])}" for r in rows)
        kb = KB([[B(t("loc_request_btn", L(c)), callback_data="loc:req:0")]])
        await qy.edit_message_text(text, reply_markup=kb, parse_mode=H)
    elif step == "req":
        ctx.user_data["await"] = "location"
        await qy.message.reply_text(t("loc_request_ask", L(c)), parse_mode=H)


async def got_location_request(update: Update, ctx: ContextTypes.DEFAULT_TYPE, text: str):
    c = _client(update)
    ctx.user_data.pop("await", None)
    rid = db.ex("INSERT INTO location_requests(client_id,text,status,created_at) VALUES(?,?,?,?)",
                (c["id"], text[:200], "new", db.now()))
    db.audit(db.client_label(c), "location.request", "location_request", rid, text[:200])
    await update.message.reply_text(t("loc_request_thanks", L(c)), reply_markup=menu(L(c)))
    await send_staff(f"📍 <b>New location request</b> from {e(db.client_label(c))}:\n{e(text)}")


# ---------------------------------------------------------------- KYC

async def ask_kyc(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    status = t("kyc_status", L(c))[c["kyc_status"] or "none"]
    ctx.user_data["await"] = "kyc"
    await update.message.reply_text(t("kyc_ask", L(c), status=status, limit=f"{config.KYC_THRESHOLD_USD:,.0f}"),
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
    await msg.reply_text(t("kyc_received", L(c)), reply_markup=menu(L(c)))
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
    c = _client(update)
    ctx.user_data["await"] = "support"
    await update.message.reply_text(t("sup_intro", L(c)))


async def got_support_message(update: Update, ctx: ContextTypes.DEFAULT_TYPE, text: str):
    c = _client(update)
    ctx.user_data.pop("await", None)
    tk = db.open_ticket_for(c["id"])
    new = tk is None
    if new:
        tk = db.create_ticket(c["id"], text)
    db.add_ticket_message(tk["id"], "client", db.client_label(c), text)
    if new:
        await update.message.reply_text(t("sup_opened", L(c), code=tk["code"]), parse_mode=H)
    head = "🆕 <b>New ticket</b>" if new else "💬 <b>Ticket message</b>"
    kb = KB([[B("✔️ Close ticket", callback_data=f"t:{tk['id']}:close")]])
    await send_staff(f"{head} {tk['code']} · {e(db.client_label(c))} [{L(c).upper()}]\n\n{e(text)}\n\n"
                     "<i>↩️ Reply to this message to answer the client.</i>",
                     link=("ticket", tk["id"]), kb=kb)


# ---------------------------------------------------------------- reviews

async def ask_rating(o):
    lang = o["lang"] or "en"
    kb = KB([[B(STARS * n if n <= 2 else f"{n}{STARS}", callback_data=f"rv:{o['id']}:{n}") for n in range(1, 6)]])
    if not application or not o["tg_id"] or o["tg_id"] < 0:
        return
    try:
        await application.bot.send_message(o["tg_id"], t("rate_ask", lang, code=o["code"]), reply_markup=kb)
    except TelegramError as ex:
        log.warning("rating ask failed: %s", ex)


async def on_review_cb(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    qy = update.callback_query
    await qy.answer()
    _, oid, n = qy.data.split(":")
    c = _client(update)
    o = db.get_order(int(oid))
    if not o or o["client_id"] != c["id"]:
        return
    n = int(n)
    db.ex("UPDATE orders SET rating=? WHERE id=?", (n, o["id"]))
    db.audit(db.client_label(c), "order.rating", "order", o["code"], str(n))
    ctx.user_data["await"] = "review"
    ctx.user_data["review_order"] = o["id"]
    await qy.edit_message_text(t("rate_thanks", L(c), stars=STARS * n))
    if n <= 3:
        await send_staff(f"⚠️ <b>Low rating {STARS * n}</b> for {o['code']} ({e(o['operator_name'] or '-')}) "
                         f"from {e(db.client_label(c))}", link=("order", o["id"]))


async def got_review(update: Update, ctx: ContextTypes.DEFAULT_TYPE, text: str):
    c = _client(update)
    oid = ctx.user_data.pop("review_order", None)
    ctx.user_data.pop("await", None)
    if oid and not text.startswith("/"):
        db.ex("UPDATE orders SET review=? WHERE id=?", (text[:500], oid))
        await send_staff(f"📝 Review for {db.get_order(oid)['code']}: {e(text[:500])}")
    await update.message.reply_text(t("review_saved", L(c)), reply_markup=menu(L(c)))


async def cmd_skip(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    c = _client(update)
    ctx.user_data.clear()
    await update.message.reply_text(t("review_saved", L(c)), reply_markup=menu(L(c)))


# ---------------------------------------------------------------- private text router

ROUTES = {}


def _routes():
    if not ROUTES:
        for key, fn in [("m_new", start_order), ("m_app", open_app), ("m_my", my_orders), ("m_sup", support_intro),
                        ("m_loc", show_locations), ("m_rates", show_rates), ("m_kyc", ask_kyc),
                        ("m_faq", show_faq), ("m_ref", show_referral), ("m_lang", ask_language)]:
            for label in i18n.all_labels(key):
                ROUTES[label] = fn
    return ROUTES


async def on_private_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    fn = _routes().get(text)
    if fn:
        ctx.user_data.pop("await", None)
        return await fn(update, ctx)
    waiting = ctx.user_data.get("await")
    if waiting == "amount":
        return await got_amount(update, ctx, text)
    if waiting == "location":
        return await got_location_request(update, ctx, text)
    if waiting == "review":
        return await got_review(update, ctx, text)
    # anything else is a support message: the client can simply chat with the bot
    return await got_support_message(update, ctx, text)


async def on_private_file(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if ctx.user_data.get("await") == "kyc":
        return await got_kyc(update, ctx)
    c = _client(update)
    tk = db.open_ticket_for(c["id"]) or db.create_ticket(c["id"], update.message.caption or "Attachment")
    db.add_ticket_message(tk["id"], "client", db.client_label(c), "[attachment] " + (update.message.caption or ""))
    chat = db.staff_chat_id()
    if chat:
        try:
            m = await update.message.copy(chat_id=chat, caption=f"📎 {tk['code']} · {db.client_label(c)}\n"
                                          f"{update.message.caption or ''}\n↩️ Reply to answer")
            db.link_staff_msg(m.message_id, "ticket", tk["id"])
        except TelegramError as ex:
            log.warning("copy failed: %s", ex)
    await update.message.reply_text(t("sup_attach", L(c), code=tk["code"]))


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
    head = "🆕 NEW ORDER" if o["status"] == "new" else "📦 ORDER"
    if o["source"] == "webapp":
        head += " · 📱 Mini App"
    t_ = (f"{head}\n{db.order_summary(o)}\n"
          f"👤 Client: {e(db.client_label(c))} · KYC: {e(c['kyc_status'] if c else '-')} · {(c['lang'] or 'en').upper()}")
    if flags:
        t_ += "\n" + " · ".join(flag_txt.get(f, f) for f in flags)
    t_ += ("\n<i>↩️ Reply to message the client · /rate " + o["code"] + " 92.5 · /meet " + o["code"] +
           " 15:00 Hotel lobby</i>")
    return t_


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
    lang = o["lang"] or "en"
    msg = t("st_" + status, lang, code=o["code"], op=o["operator_name"] or "operator") \
        if ("st_" + status) in i18n.T else f"{o['code']}: {status}"
    if note:
        msg += f"\n{t('note', lang)}: {note}"
    await notify_client(o["tg_id"], msg)
    await push_order_to_staff(oid)
    if status == "completed":
        await ask_rating(o)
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
        ops = db.q("SELECT * FROM operators WHERE active=1 ORDER BY on_shift DESC, name")
        kb = _grid([B(("🟢 " if op["on_shift"] else "⚪ ") + op["name"], callback_data=f"oa:{oid}:{op['id']}")
                    for op in ops], 2)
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
        for o in db.q("SELECT id, flags FROM orders WHERE client_id=? AND status IN ('new','accepted','in_progress')",
                      (cid,)):
            flags = ",".join(f for f in (o["flags"] or "").split(",") if f and f != "kyc_required")
            db.ex("UPDATE orders SET flags=? WHERE id=?", (flags, o["id"]))
            await push_order_to_staff(o["id"])
        await notify_client(c["tg_id"], t("kyc_ok", L(c)))
    else:
        await notify_client(c["tg_id"], t("kyc_no", L(c)))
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
    tk = db.q1("SELECT t.*, c.tg_id, c.lang FROM tickets t JOIN clients c ON c.id=t.client_id WHERE t.id=?", (tid,))
    db.ex("UPDATE tickets SET status='closed', updated_at=? WHERE id=?", (db.now(), tid))
    db.audit(actor, "ticket.close", "ticket", tk["code"])
    await notify_client(tk["tg_id"], t("sup_closed", tk["lang"], code=tk["code"]))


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
        ok = await notify_client(o["tg_id"], t("op_msg", o["lang"], code=o["code"], author=e(author), text=e(text)),
                                 html_mode=True)
        db.ex("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
              (o["id"], o["status"], author, "Message to client: " + text[:200], db.now()))
    try:
        await msg.set_reaction("👍" if ok else "👎")
    except TelegramError:
        pass


async def reply_ticket(tid: int, author: str, text: str) -> bool:
    tk = db.q1("SELECT t.*, c.tg_id, c.lang FROM tickets t JOIN clients c ON c.id=t.client_id WHERE t.id=?", (tid,))
    db.add_ticket_message(tid, "staff", author, text)
    db.audit(author, "ticket.reply", "ticket", tk["code"], text[:120])
    return await notify_client(tk["tg_id"], t("sup_reply", tk["lang"], code=tk["code"], text=e(text)), html_mode=True)


async def cmd_bindstaff(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type == ChatType.PRIVATE:
        await update.message.reply_text("Run /bindstaff inside your private staff group.")
        return
    db.set_setting("staff_chat_id", chat.id)
    db.audit(update.effective_user.full_name, "staff.bind", "chat", chat.id, chat.title or "")
    await update.message.reply_text(
        f"✅ This group is now the staff panel.\nChat id: <code>{chat.id}</code>\n"
        "New orders, tickets, KYC uploads, location requests and alerts will appear here.\n\n"
        "Commands:\n/stats · last 24h summary\n/rate ORD-1001 92.5 · fix the final rate\n"
        "/meet ORD-1001 2026-12-06 15:00 Hotel lobby · set meeting\n/order ORD-1001 · show an order\n"
        "/shift · start or end your shift\n/team · who is on shift", parse_mode=H)


def _staff_only(update: Update) -> bool:
    return update.effective_chat.id == db.staff_chat_id()


async def cmd_rate(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _staff_only(update):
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
    await notify_client(o["tg_id"], t("final_rate", o["lang"], code=o["code"], rate=f"{rate:g}", cur=o["currency"]))
    await push_order_to_staff(oid)


MEET_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{1,2}:\d{2}|\d{1,2}:\d{2})\s*(.*)$")


def parse_meet_time(s: str) -> datetime | None:
    """'2026-12-06 15:00' or '15:00' (today, or tomorrow if already past) in config.TIMEZONE."""
    tz = ZoneInfo(config.TIMEZONE)
    s = s.strip()
    try:
        if len(s) <= 5:
            hh, mm = map(int, s.split(":"))
            now = datetime.now(tz)
            dt = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            return dt if dt > now else dt + timedelta(days=1)
        return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    except ValueError:
        return None


async def set_meeting(oid: int, when: str, place: str, actor: str) -> tuple[bool, str]:
    dt = parse_meet_time(when) if when else None
    if when and not dt:
        return False, "Time format: 15:00 or 2026-12-06 15:00"
    when_txt = dt.strftime("%Y-%m-%d %H:%M") if dt else ""
    o = db.get_order(oid)
    db.ex("UPDATE orders SET meet_time=?, meet_place=?, meet_reminded=0, updated_at=? WHERE id=?",
          (when_txt, place, db.now(), oid))
    db.ex("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
          (oid, o["status"], actor, f"Meeting set: {when_txt} {config.TIMEZONE} · {place}", db.now()))
    db.audit(actor, "order.meeting", "order", o["code"], f"{when_txt} {place}")
    o = db.get_order(oid)
    await notify_client(o["tg_id"], t("meeting", o["lang"], code=o["code"], time=f"{when_txt} ({config.TIMEZONE})",
                                      place=e(place or "-"), op=e(o["operator_name"] or "-")), html_mode=True)
    await push_order_to_staff(oid)
    return True, f"Meeting for {o['code']}: {when_txt} {place}"


async def cmd_meet(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _staff_only(update):
        return
    if not ctx.args:
        await update.message.reply_text("Usage: /meet ORD-1001 2026-12-06 15:00 Hotel lobby  (or just 15:00 Place)")
        return
    o = db.get_order_by_code(ctx.args[0])
    m = MEET_RE.match(" ".join(ctx.args[1:]))
    if not o or not m:
        await update.message.reply_text("Usage: /meet ORD-1001 2026-12-06 15:00 Hotel lobby  (or just 15:00 Place)")
        return
    ok, info = await set_meeting(o["id"], m.group(1), m.group(2), update.effective_user.full_name)
    await update.message.reply_text(("📌 " if ok else "⚠️ ") + info)


async def cmd_order(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _staff_only(update) or not ctx.args:
        return
    o = db.get_order_by_code(ctx.args[0])
    if not o:
        await update.message.reply_text("Order not found.")
        return
    await update.message.reply_text(staff_order_text(o), parse_mode=H, reply_markup=staff_keyboard(o))


async def cmd_shift(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _staff_only(update):
        return
    u = update.effective_user
    op = db.q1("SELECT * FROM operators WHERE lower(tg_username)=lower(?)", (u.username or "",))
    if not op:
        db.ex("INSERT INTO operators(name,tg_username,active) VALUES(?,?,1)", (u.full_name, u.username or ""))
        op = db.q1("SELECT * FROM operators ORDER BY id DESC LIMIT 1")
    await toggle_shift(op["id"], u.full_name)
    op = db.q1("SELECT * FROM operators WHERE id=?", (op["id"],))
    await update.message.reply_text(f"{'🟢' if op['on_shift'] else '⚪'} {op['name']} is "
                                    f"{'on shift' if op['on_shift'] else 'off shift'}.")


async def toggle_shift(opid: int, actor: str):
    op = db.q1("SELECT * FROM operators WHERE id=?", (opid,))
    on = 0 if op["on_shift"] else 1
    db.ex("UPDATE operators SET on_shift=?, shift_started=? WHERE id=?", (on, db.now() if on else None, opid))
    db.audit(actor, "shift.start" if on else "shift.end", "operator", op["name"])


async def cmd_team(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _staff_only(update):
        return
    ops = db.q("""SELECT op.*, SUM(o.status IN ('accepted','in_progress')) act FROM operators op
                  LEFT JOIN orders o ON o.operator_id=op.id WHERE op.active=1 GROUP BY op.id
                  ORDER BY op.on_shift DESC, op.name""")
    lines = [f"{'🟢' if r['on_shift'] else '⚪'} {e(r['name'])} · {r['act'] or 0} active" for r in ops]
    await update.message.reply_text("<b>Team</b>\n" + "\n".join(lines), parse_mode=H)


def daily_summary_text() -> str:
    s = db.q1("""SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN status='completed' THEN usd_value END),0) vol,
                 COALESCE(SUM(CASE WHEN status='completed' THEN usd_value*fee_pct/100 END),0) rev,
                 SUM(status='new') new, SUM(status IN ('accepted','in_progress')) active,
                 SUM(status='completed') done FROM orders WHERE created_at >= datetime('now','-1 day')""")
    tickets = db.q1("SELECT COUNT(*) n FROM tickets WHERE status!='closed'")["n"]
    kyc = db.q1("SELECT COUNT(*) n FROM clients WHERE kyc_status='pending'")["n"]
    rating = db.q1("SELECT AVG(rating) a, COUNT(rating) n FROM orders WHERE rating IS NOT NULL "
                   "AND updated_at >= datetime('now','-1 day')")
    top = db.q("""SELECT co.flag, co.name, COUNT(*) n FROM orders o JOIN countries co ON co.code=o.country_code
                  WHERE o.created_at >= datetime('now','-1 day') GROUP BY co.code ORDER BY n DESC LIMIT 3""")
    top_txt = ", ".join(f"{r['flag']} {r['name']} ({r['n']})" for r in top) or "-"
    rt = f"{rating['a']:.1f}⭐ ({rating['n']})" if rating["n"] else "-"
    return (f"📊 <b>Last 24 hours</b>\nOrders: {s['n']} · new {s['new'] or 0} · active {s['active'] or 0} · "
            f"done {s['done'] or 0}\nCompleted volume: ${s['vol']:,.0f} · fee revenue ≈ ${s['rev']:,.0f}\n"
            f"Rating: {rt}\nOpen tickets: {tickets} · KYC to review: {kyc}\nTop countries: {top_txt}")


async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _staff_only(update):
        return
    await update.message.reply_text(daily_summary_text(), parse_mode=H)


# ---------------------------------------------------------------- helpers used by the dashboard / mini app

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


async def send_login_code(tg_id: int, code: str, username: str) -> bool:
    if not application:
        return False
    try:
        await application.bot.send_message(tg_id, f"🔐 Dashboard login code for <b>{e(username)}</b>: "
                                                  f"<code>{code}</code>\nValid for 5 minutes. If this wasn't you, "
                                                  "change your password.", parse_mode=H)
        return True
    except TelegramError as ex:
        log.warning("login code failed: %s", ex)
        return False


def is_running() -> bool:
    return application is not None


# ---------------------------------------------------------------- background jobs

async def check_stale_orders():
    rows = db.q(f"""SELECT id FROM orders WHERE status='new' AND COALESCE(stale_alerted,0)=0
                    AND created_at <= datetime('now','-{config.STALE_MINUTES} minutes')
                    AND created_at >= datetime('now','-1 day')""")
    for r in rows:
        o = db.get_order(r["id"])
        db.ex("UPDATE orders SET stale_alerted=1 WHERE id=?", (o["id"],))
        on_shift = db.q("SELECT tg_username FROM operators WHERE on_shift=1 AND tg_username!=''")
        tags = " ".join("@" + x["tg_username"] for x in on_shift)
        await send_staff(f"⏰ <b>{o['code']}</b> has been waiting over {config.STALE_MINUTES} min "
                         f"({e(o['city_name'])}, {db.fmt_amount(o['amount'])} {o['currency']}). {tags}",
                         link=("order", o["id"]))


async def check_meeting_reminders():
    tz = ZoneInfo(config.TIMEZONE)
    now = datetime.now(tz)
    for o in db.q("""SELECT id FROM orders WHERE meet_time IS NOT NULL AND meet_time!='' AND COALESCE(meet_reminded,0)=0
                     AND status IN ('accepted','in_progress')"""):
        o = db.get_order(o["id"])
        try:
            dt = datetime.strptime(o["meet_time"], "%Y-%m-%d %H:%M").replace(tzinfo=tz)
        except ValueError:
            continue
        if now <= dt <= now + timedelta(minutes=config.MEETING_REMINDER_MIN):
            db.ex("UPDATE orders SET meet_reminded=1 WHERE id=?", (o["id"],))
            await notify_client(o["tg_id"], t("meeting_reminder", o["lang"], code=o["code"], time=o["meet_time"][11:],
                                              place=o["meet_place"] or "-"))
            await send_staff(f"⏰ Meeting for <b>{o['code']}</b> at {o['meet_time'][11:]} · {e(o['meet_place'])} · "
                             f"{e(o['operator_name'] or 'unassigned')}", link=("order", o["id"]))


async def background_loop():
    last_rates = datetime.min.replace(tzinfo=timezone.utc)
    while True:
        try:
            await check_stale_orders()
            await check_meeting_reminders()
            if config.LIVE_RATES and datetime.now(timezone.utc) - last_rates > timedelta(minutes=config.RATES_REFRESH_MIN):
                last_rates = datetime.now(timezone.utc)
                await rates.refresh()
        except Exception:
            log.exception("background job failed")
        await asyncio.sleep(60)


def start_background():
    global _bg_task
    if _bg_task is None:
        _bg_task = asyncio.create_task(background_loop())


async def stop_background():
    global _bg_task
    if _bg_task:
        _bg_task.cancel()
        _bg_task = None


# ---------------------------------------------------------------- lifecycle

def build() -> Application:
    app = ApplicationBuilder().token(config.BOT_TOKEN).build()
    private = filters.ChatType.PRIVATE
    app.add_handler(CommandHandler(["start", "menu", "help"], cmd_start))
    app.add_handler(CommandHandler("cancel", cmd_cancel, filters=private))
    app.add_handler(CommandHandler("skip", cmd_skip, filters=private))
    app.add_handler(CommandHandler("myid", cmd_myid))
    app.add_handler(CommandHandler("bindstaff", cmd_bindstaff))
    app.add_handler(CommandHandler("rate", cmd_rate))
    app.add_handler(CommandHandler("meet", cmd_meet))
    app.add_handler(CommandHandler("order", cmd_order))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("shift", cmd_shift))
    app.add_handler(CommandHandler("team", cmd_team))
    app.add_handler(CallbackQueryHandler(on_lang_cb, pattern=r"^lang:"))
    app.add_handler(CallbackQueryHandler(on_order_cb, pattern=r"^no:"))
    app.add_handler(CallbackQueryHandler(on_repeat_cb, pattern=r"^rep:"))
    app.add_handler(CallbackQueryHandler(on_review_cb, pattern=r"^rv:"))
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
    start_background()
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
    try:
        if webapp_ok():
            await app.bot.set_chat_menu_button(menu_button=MenuButtonWebApp(
                "Order", WebAppInfo(f"{config.WEBAPP_URL}/app")))
    except TelegramError as ex:
        log.warning("menu button: %s", ex)
    log.info("Bot @%s is running", me.username)


async def stop_bot():
    global application
    await stop_background()
    if application:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()
        application = None
