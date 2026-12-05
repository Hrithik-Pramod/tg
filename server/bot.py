"""БЛАГООБМЕН demo Telegram bot (python-telegram-bot 22).

- /start: greeting + button that opens the Mini App
- /rates: demo rates
- /myorders: the user's orders created in the Mini App
- /bindstaff (in a group): new orders and status changes are posted there with operator buttons
- DMs the client when their order changes status
"""
import asyncio
import html
import logging

from telegram import (
    BotCommand, InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonWebApp, Update, WebAppInfo,
)
from telegram.constants import ChatType, ParseMode
from telegram.error import TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from . import config, db, orders
from .rates import CURRENCIES, DEFAULT_MARKUP, fmt_rate, rate

log = logging.getLogger("blago.bot")
_app: Application | None = None

T = {
    "ru": {
        "hello": "Привет, {name}! 👋\n\n<b>БЛАГООБМЕН</b> — самый добрый обменник.\nКруглосуточно 24/7 · добрые курсы · скидки при большом объёме.\n\n<i>Демо-версия для презентации: курсы и реквизиты ненастоящие.</i>",
        "open": "💱 Открыть обменник",
        "rates": "📈 Курсы",
        "my": "📋 Мои заявки",
        "site": "🌐 blago.cx (демо)",
        "rates_title": "📈 <b>Курсы (демо)</b>",
        "no_orders": "У вас пока нет заявок. Нажмите «Открыть обменник», чтобы создать первую.",
        "my_title": "📋 <b>Ваши заявки</b>",
        "st": {"awaiting_payment": "⏳ Ожидает оплату", "checking": "🔎 Проверка AML", "payout_sent": "💸 Выплата отправлена",
               "completed": "✅ Выполнено", "flagged": "🚩 На проверке", "cancelled": "✖️ Отменена"},
        "dm": {
            "awaiting_payment": "🧾 Заявка <b>#{id}</b> создана.\n{a} → {b}\nКурс зафиксирован на 20 минут.",
            "checking": "🔎 Заявка <b>#{id}</b>: оплата получена, идёт проверка AML.",
            "payout_sent": "💸 Заявка <b>#{id}</b>: выплата {b} отправлена.",
            "completed": "✅ Заявка <b>#{id}</b> выполнена! Улыбаетесь 🙂\nСпасибо, что выбрали БЛАГООБМЕН.",
            "flagged": "🚩 Заявка <b>#{id}</b> на дополнительной проверке. Оператор свяжется с вами в течение 15 минут.",
            "cancelled": "✖️ Заявка <b>#{id}</b> отменена.",
        },
        "bound": "✅ Эта группа подключена как операторская. Новые заявки будут приходить сюда.",
        "unbound": "Операторская группа отключена.",
        "group_only": "Команду /bindstaff нужно отправить в группе операторов.",
    },
    "en": {
        "hello": "Hi, {name}! 👋\n\n<b>БЛАГООБМЕН</b> — the kindest exchanger.\n24/7 service · friendly rates · volume discounts.\n\n<i>Demo build for a presentation: rates and payment details are not real.</i>",
        "open": "💱 Open exchanger",
        "rates": "📈 Rates",
        "my": "📋 My orders",
        "site": "🌐 blago.cx (demo)",
        "rates_title": "📈 <b>Rates (demo)</b>",
        "no_orders": "You have no orders yet. Tap “Open exchanger” to create one.",
        "my_title": "📋 <b>Your orders</b>",
        "st": {"awaiting_payment": "⏳ Awaiting payment", "checking": "🔎 AML check", "payout_sent": "💸 Payout sent",
               "completed": "✅ Completed", "flagged": "🚩 Under review", "cancelled": "✖️ Cancelled"},
        "dm": {
            "awaiting_payment": "🧾 Order <b>#{id}</b> created.\n{a} → {b}\nRate locked for 20 minutes.",
            "checking": "🔎 Order <b>#{id}</b>: payment received, AML check in progress.",
            "payout_sent": "💸 Order <b>#{id}</b>: payout of {b} sent.",
            "completed": "✅ Order <b>#{id}</b> completed! Time to smile 🙂\nThank you for choosing БЛАГООБМЕН.",
            "flagged": "🚩 Order <b>#{id}</b> is under additional review. An operator will contact you within 15 minutes.",
            "cancelled": "✖️ Order <b>#{id}</b> cancelled.",
        },
        "bound": "✅ This group is now the operator group. New orders will be posted here.",
        "unbound": "Operator group disconnected.",
        "group_only": "Send /bindstaff inside the operators' group.",
    },
}

RATE_PAIRS = [("USDTTRC20", "SBERRUB"), ("SBERRUB", "USDTTRC20"), ("BTC", "USDTTRC20"), ("GRAM", "USDTTRC20"), ("USDTTRC20", "CASHUSD")]


def lang_of(user) -> str:
    code = (getattr(user, "language_code", None) or "ru").lower()
    return "en" if code.startswith("en") else "ru"


def settings() -> dict:
    return db.get_kv("settings", {}) or {}


def staff_chat_id() -> int | None:
    v = db.get_kv("staff_chat_id") or config.STAFF_CHAT_ID
    try:
        return int(v) if v else None
    except ValueError:
        return None


def open_button(lang: str, start_param: str = "") -> InlineKeyboardButton | None:
    if not config.WEBAPP_URL:
        return None
    url = config.WEBAPP_URL + "/#tg"
    if config.webapp_is_https():
        return InlineKeyboardButton(T[lang]["open"], web_app=WebAppInfo(url=url))
    return InlineKeyboardButton(T[lang]["open"], url=url)


def main_keyboard(lang: str) -> InlineKeyboardMarkup:
    rows = []
    b = open_button(lang)
    if b:
        rows.append([b])
    rows.append([InlineKeyboardButton(T[lang]["rates"], callback_data="rates"), InlineKeyboardButton(T[lang]["my"], callback_data="my")])
    if config.WEBAPP_URL:
        rows.append([InlineKeyboardButton(T[lang]["site"], url=config.WEBAPP_URL + "/#web")])
    return InlineKeyboardMarkup(rows)


def rates_text(lang: str) -> str:
    markup = float(settings().get("markup", DEFAULT_MARKUP))
    lines = [T[lang]["rates_title"], ""]
    for a, b in RATE_PAIRS:
        lines.append(f"<code>{a}→{b}</code>\n{fmt_rate(a, b, rate(a, b, markup))}")
    lines.append("")
    lines.append("Silver $1 000+: +0.3% · VIP $5 000+: +0.7%" if lang == "en" else "Серебро от $1 000: +0.3% · VIP от $5 000: +0.7%")
    return "\n".join(lines)


def my_orders_text(user_id: int, lang: str) -> str:
    mine = [o for o in db.list_orders() if (o.get("client") or {}).get("tgId") == user_id][:10]
    if not mine:
        return T[lang]["no_orders"]
    items = [f"<b>#{o['id']}</b> · {orders.amount(o, 'from')} → {orders.amount(o, 'to')}\n{T[lang]['st'].get(o['status'], o['status'])}" for o in mine]
    return "\n\n".join([T[lang]["my_title"], *items])


# ---------------- handlers ----------------
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    u = update.effective_user
    lang = lang_of(u)
    await update.effective_message.reply_text(
        T[lang]["hello"].format(name=html.escape(u.first_name or "")), parse_mode=ParseMode.HTML, reply_markup=main_keyboard(lang))


async def cmd_rates(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    lang = lang_of(update.effective_user)
    await update.effective_message.reply_text(rates_text(lang), parse_mode=ParseMode.HTML, reply_markup=main_keyboard(lang))


async def cmd_my(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    lang = lang_of(update.effective_user)
    await update.effective_message.reply_text(my_orders_text(update.effective_user.id, lang), parse_mode=ParseMode.HTML, reply_markup=main_keyboard(lang))


async def cmd_bindstaff(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    lang = lang_of(update.effective_user)
    chat = update.effective_chat
    if chat.type not in (ChatType.GROUP, ChatType.SUPERGROUP):
        await update.effective_message.reply_text(T[lang]["group_only"])
        return
    db.set_kv("staff_chat_id", chat.id)
    await update.effective_message.reply_text(T[lang]["bound"])


async def cmd_unbindstaff(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    db.set_kv("staff_chat_id", None)
    await update.effective_message.reply_text(T[lang_of(update.effective_user)]["unbound"])


async def on_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    lang = lang_of(q.from_user)
    data = q.data or ""
    if data == "rates":
        await q.answer()
        await q.message.reply_text(rates_text(lang), parse_mode=ParseMode.HTML, reply_markup=main_keyboard(lang))
    elif data == "my":
        await q.answer()
        await q.message.reply_text(my_orders_text(q.from_user.id, lang), parse_mode=ParseMode.HTML, reply_markup=main_keyboard(lang))
    elif data.startswith("op:"):
        _, action, order_id = data.split(":", 2)
        prev, cur = orders.apply(order_id, action)
        if cur is None:
            await q.answer("Нет изменений / no change")
            return
        await q.answer("OK")
        operator = q.from_user.username or q.from_user.first_name
        db.set_kv(f"staff_by:{order_id}", operator)
        await notify(prev, cur)


# ---------------- notifications ----------------
def staff_text(o: dict) -> str:
    st = T["ru"]["st"].get(o["status"], o["status"])
    req = o.get("requisites") or {}
    target = req.get("address") or req.get("card") or req.get("phone") or req.get("city") or ""
    client = o.get("client") or {}
    who = f"@{client['username']}" if client.get("username") else html.escape(o.get("contact") or "—")
    aml = o.get("aml")
    src = "Telegram" if o.get("source") == "tg" else "Сайт"
    lines = [
        f"🧾 <b>Заявка #{o['id']}</b> · {st}",
        f"{orders.amount(o, 'from')} → <b>{orders.amount(o, 'to')}</b>  (≈ ${o.get('usd', 0):,.0f})".replace(",", " "),
        f"Курс: {fmt_rate(o['from'], o['to'], o['rate'])}" + (f" · {o['tier'].upper()} +{o.get('tierBonus')}%" if o.get("tier") not in (None, "standard") else ""),
        f"Клиент: {who} · источник: {src}",
        f"Реквизиты: <code>{html.escape(str(target))}</code>" + (f" · {html.escape(req['name'])}" if req.get("name") else ""),
    ]
    if o.get("paidClaimedAt"):
        lines.append("☑️ Клиент нажал «Я оплатил»")
    if aml:
        lines.append(("🔴" if aml.get("level") == "high" else "🟢") + f" AML risk: {aml.get('score')}%")
    if o.get("txid"):
        lines.append(f"TXID: <code>{o['txid'][:16]}…</code>")
    by = db.get_kv(f"staff_by:{o['id']}")
    if by:
        lines.append(f"Оператор: {html.escape(str(by))}")
    if o.get("review"):
        lines.append(f"⭐️ {o['review'].get('stars')} {html.escape(o['review'].get('text') or '')}")
    lines.append("<i>DEMO</i>")
    return "\n".join(lines)


def staff_keyboard(o: dict) -> InlineKeyboardMarkup | None:
    s, oid = o["status"], o["id"]
    rows = []
    if s in ("awaiting_payment", "checking") and not o.get("paymentReceivedAt"):
        rows.append([InlineKeyboardButton("💰 Оплата получена", callback_data=f"op:paid:{oid}")])
    if s in ("awaiting_payment", "checking"):
        rows.append([InlineKeyboardButton("✅ Одобрить и выплатить", callback_data=f"op:approve:{oid}"),
                     InlineKeyboardButton("🚩 Флаг AML", callback_data=f"op:flag:{oid}")])
    if s == "flagged":
        rows.append([InlineKeyboardButton("🛡 Снять флаг", callback_data=f"op:unflag:{oid}"),
                     InlineKeyboardButton("✖️ Отменить", callback_data=f"op:cancel:{oid}")])
    if s == "payout_sent":
        rows.append([InlineKeyboardButton("✅ Завершить", callback_data=f"op:complete:{oid}")])
    return InlineKeyboardMarkup(rows) if rows else None


async def notify(prev: dict | None, cur: dict) -> None:
    if _app is None:
        return
    bot = _app.bot
    changed = prev is None or prev.get("status") != cur.get("status")
    review_added = prev is not None and not prev.get("review") and cur.get("review")
    claimed = prev is not None and not prev.get("paidClaimedAt") and cur.get("paidClaimedAt")
    if not (changed or review_added or claimed):
        return

    chat = staff_chat_id()
    if chat:
        key = f"staff_msg:{cur['id']}"
        msg_id = db.get_kv(key)
        try:
            if msg_id:
                await bot.edit_message_text(staff_text(cur), chat_id=chat, message_id=msg_id, parse_mode=ParseMode.HTML, reply_markup=staff_keyboard(cur))
            else:
                m = await bot.send_message(chat, staff_text(cur), parse_mode=ParseMode.HTML, reply_markup=staff_keyboard(cur))
                db.set_kv(key, m.message_id)
        except TelegramError as e:
            log.warning("staff notify failed: %s", e)

    client = cur.get("client") or {}
    if changed and client.get("tgId") and client.get("verified"):
        lang = "en" if (client.get("lang") or "ru").startswith("en") else "ru"
        tpl = T[lang]["dm"].get(cur["status"])
        if tpl:
            kb = None
            b = open_button(lang)
            if b:
                kb = InlineKeyboardMarkup([[b]])
            try:
                await bot.send_message(client["tgId"], tpl.format(id=cur["id"], a=orders.amount(cur, "from"), b=orders.amount(cur, "to")),
                                       parse_mode=ParseMode.HTML, reply_markup=kb)
            except TelegramError as e:
                log.warning("client DM failed: %s", e)


def schedule_notify(prev: dict | None, cur: dict) -> None:
    if _app is None:
        return
    try:
        asyncio.get_running_loop().create_task(notify(prev, cur))
    except RuntimeError:
        pass


# ---------------- lifecycle ----------------
async def start() -> Application | None:
    global _app
    if not config.BOT_TOKEN:
        log.warning("BOT_TOKEN is empty: running the web app without the Telegram bot")
        return None
    app = Application.builder().token(config.BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("rates", cmd_rates))
    app.add_handler(CommandHandler("myorders", cmd_my))
    app.add_handler(CommandHandler("bindstaff", cmd_bindstaff))
    app.add_handler(CommandHandler("unbindstaff", cmd_unbindstaff))
    app.add_handler(CallbackQueryHandler(on_callback))
    await app.initialize()
    try:
        await app.bot.set_my_commands([
            BotCommand("start", "Главное меню / Main menu"),
            BotCommand("rates", "Курсы / Rates"),
            BotCommand("myorders", "Мои заявки / My orders"),
        ])
        if config.webapp_is_https():
            await app.bot.set_chat_menu_button(menu_button=MenuButtonWebApp("Обмен", WebAppInfo(url=config.WEBAPP_URL + "/#tg")))
    except TelegramError as e:
        log.warning("could not set commands/menu button: %s", e)
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)
    _app = app
    me = await app.bot.get_me()
    log.info("Telegram bot @%s is running", me.username)
    return app


async def stop() -> None:
    global _app
    if _app is None:
        return
    await _app.updater.stop()
    await _app.stop()
    await _app.shutdown()
    _app = None


def is_running() -> bool:
    return _app is not None


def username() -> str | None:
    return _app.bot.username if _app else None
