"""Client-facing texts in English and Russian. Staff-facing texts stay in English.

Add a language: add its code to LANGS and a value for every key below.
"""
LANGS = {"en": "🇬🇧 English", "ru": "🇷🇺 Русский"}

T = {
    # menu buttons
    "m_new": {"en": "💱 New order", "ru": "💱 Новая заявка"},
    "m_app": {"en": "📱 Order in app", "ru": "📱 Заявка в приложении"},
    "m_my": {"en": "📦 My orders", "ru": "📦 Мои заявки"},
    "m_sup": {"en": "💬 Support", "ru": "💬 Поддержка"},
    "m_loc": {"en": "📍 Locations", "ru": "📍 Локации"},
    "m_rates": {"en": "💹 Rates", "ru": "💹 Курсы"},
    "m_kyc": {"en": "🪪 Verify ID", "ru": "🪪 Верификация"},
    "m_faq": {"en": "❓ FAQ", "ru": "❓ Вопросы"},
    "m_ref": {"en": "🎁 Invite friends", "ru": "🎁 Пригласить друзей"},
    "m_lang": {"en": "🌐 Language", "ru": "🌐 Язык"},

    "choose_lang": {"en": "Choose your language:", "ru": "Выберите язык:"},
    "lang_set": {"en": "Language set to English.", "ru": "Язык: русский."},
    "welcome": {
        "en": "👋 Welcome to <b>{brand}</b>!\n\nCash withdrawals, cash ⇄ USDT exchange, bill payments and bank "
              "transfers in 60+ countries.\n\nChoose an option below, or just type your question and a manager "
              "will reply here.",
        "ru": "👋 Добро пожаловать в <b>{brand}</b>!\n\nВыдача наличных, обмен наличных ⇄ USDT, оплата счетов и "
              "банковские переводы в 60+ странах.\n\nВыберите действие ниже или просто напишите вопрос, "
              "менеджер ответит здесь."},
    "cancelled": {"en": "Cancelled. What would you like to do?", "ru": "Отменено. Что хотите сделать?"},
    "blocked": {"en": "Your account is on hold. Please contact support.",
                "ru": "Ваш аккаунт приостановлен. Напишите в поддержку."},

    # order wizard
    "step_svc": {"en": "<b>New order · step 1/5</b>\nWhich service do you need?",
                 "ru": "<b>Новая заявка · шаг 1/5</b>\nКакая услуга нужна?"},
    "step_reg": {"en": "<b>New order · step 2/5</b>\nChoose a region:", "ru": "<b>Новая заявка · шаг 2/5</b>\nВыберите регион:"},
    "step_cty": {"en": "<b>New order · step 2/5</b>\n{region}: choose a country",
                 "ru": "<b>Новая заявка · шаг 2/5</b>\n{region}: выберите страну"},
    "step_city": {"en": "<b>New order · step 3/5</b>\n{country}: choose a city",
                  "ru": "<b>Новая заявка · шаг 3/5</b>\n{country}: выберите город"},
    "step_cur": {"en": "<b>New order · step 4/5</b>\n📍 {city}\nWhich currency is the amount in?",
                 "ru": "<b>Новая заявка · шаг 4/5</b>\n📍 {city}\nВ какой валюте сумма?"},
    "step_amt": {"en": "<b>New order · step 5/5</b>\nType the amount in <b>{cur}</b> (numbers only, e.g. 1500):",
                 "ru": "<b>Новая заявка · шаг 5/5</b>\nВведите сумму в <b>{cur}</b> (только цифры, например 1500):"},
    "back": {"en": "⬅️ Back", "ru": "⬅️ Назад"},
    "need_number": {"en": "Please type a number, for example 1500.", "ru": "Введите число, например 1500."},
    "confirm_title": {"en": "<b>Please confirm your order</b>", "ru": "<b>Подтвердите заявку</b>"},
    "indicative": {"en": "📈 Indicative rate: {rate} {cur}/USDT · fee {fee}% · ≈ ${usd}",
                   "ru": "📈 Ориентировочный курс: {rate} {cur}/USDT · комиссия {fee}% · ≈ ${usd}"},
    "indicative_note": {"en": "<i>Indicative only. Your operator confirms the final rate.</i>",
                        "ru": "<i>Курс ориентировочный. Итоговый курс подтвердит оператор.</i>"},
    "kyc_hint": {"en": "\n🪪 Amounts over ${limit} need ID verification. You can place the order now and upload "
                       "your ID via 🪪 Verify ID.",
                 "ru": "\n🪪 Для сумм свыше ${limit} нужна верификация. Оформите заявку и загрузите документ "
                       "через 🪪 Верификация."},
    "over_limit": {"en": "\n⚠️ This order is above your daily limit and will be reviewed by a manager.",
                   "ru": "\n⚠️ Заявка превышает ваш дневной лимит и будет проверена менеджером."},
    "confirm": {"en": "✅ Confirm", "ru": "✅ Подтвердить"},
    "cancel": {"en": "✖️ Cancel", "ru": "✖️ Отмена"},
    "order_cancelled": {"en": "Order cancelled.", "ru": "Заявка отменена."},
    "order_expired": {"en": "This order expired. Tap 💱 New order to start again.",
                      "ru": "Заявка устарела. Нажмите 💱 Новая заявка."},
    "order_created": {"en": "🎫 Your order <b>{code}</b> is registered.\n\n{summary}\n\nAn operator will pick it up "
                            "shortly. You'll get an update here at every step.",
                      "ru": "🎫 Ваша заявка <b>{code}</b> принята.\n\n{summary}\n\nОператор скоро возьмёт её в "
                            "работу. Здесь вы будете получать обновления."},
    "no_orders": {"en": "You have no orders yet. Tap 💱 New order to create one.",
                  "ru": "У вас пока нет заявок. Нажмите 💱 Новая заявка."},
    "my_orders": {"en": "<b>Your latest orders</b>", "ru": "<b>Ваши последние заявки</b>"},
    "repeat": {"en": "🔁 Repeat {code}", "ru": "🔁 Повторить {code}"},
    "repeat_unavailable": {"en": "This location is no longer available.", "ru": "Эта локация больше недоступна."},

    # rates, faq, locations
    "rates_title": {"en": "<b>💹 Indicative rates · per 1 USDT</b>", "ru": "<b>💹 Ориентировочные курсы · за 1 USDT</b>"},
    "rates_note": {"en": "<i>Indicative only, the final rate is confirmed by an operator.</i>",
                   "ru": "<i>Курсы ориентировочные, итоговый курс подтверждает оператор.</i>"},
    "fee": {"en": "fee", "ru": "комиссия"},
    "loc_title": {"en": "<b>📍 We work in {n} countries and {m} cities.</b>\nChoose a region:",
                  "ru": "<b>📍 Мы работаем в {n} странах и {m} городах.</b>\nВыберите регион:"},
    "loc_request_btn": {"en": "➕ Request a new location", "ru": "➕ Предложить новую локацию"},
    "loc_request_ask": {"en": "Type the country and city you'd like us to cover (e.g. <i>Spain, Malaga</i>):",
                        "ru": "Напишите страну и город, где вы хотите нас видеть (например, <i>Испания, Малага</i>):"},
    "loc_request_thanks": {"en": "🙏 Thanks! We've noted your request and will let you know when it's available.",
                           "ru": "🙏 Спасибо! Мы учли ваш запрос и сообщим, когда локация появится."},

    # kyc
    "kyc_status": {"en": {"verified": "✅ Verified", "pending": "⏳ Under review",
                          "rejected": "⛔ Rejected, please upload again", "none": "Not verified"},
                   "ru": {"verified": "✅ Пройдена", "pending": "⏳ На проверке",
                          "rejected": "⛔ Отклонена, загрузите снова", "none": "Не пройдена"}},
    "kyc_ask": {"en": "<b>🪪 ID verification</b>\nStatus: {status}\n\nOrders over ${limit} need a verified ID.\n"
                      "Send a clear photo of your passport or ID card now.",
                "ru": "<b>🪪 Верификация</b>\nСтатус: {status}\n\nДля заявок свыше ${limit} нужна верификация.\n"
                      "Отправьте чёткое фото паспорта или ID-карты."},
    "kyc_received": {"en": "📨 Thanks! Your document is under review. We'll notify you here.",
                     "ru": "📨 Спасибо! Документ на проверке. Мы сообщим результат здесь."},
    "kyc_ok": {"en": "✅ Your ID is verified. Thank you!", "ru": "✅ Верификация пройдена. Спасибо!"},
    "kyc_no": {"en": "⛔ We couldn't verify your ID. Please send a clearer photo via 🪪 Verify ID.",
               "ru": "⛔ Не удалось проверить документ. Отправьте более чёткое фото через 🪪 Верификация."},

    # support
    "sup_intro": {"en": "💬 Type your question and a manager will answer right here.",
                  "ru": "💬 Напишите вопрос, менеджер ответит прямо здесь."},
    "sup_opened": {"en": "🎫 Ticket <b>{code}</b> opened. A manager will reply shortly.",
                   "ru": "🎫 Обращение <b>{code}</b> создано. Менеджер скоро ответит."},
    "sup_reply": {"en": "💬 <b>Support</b> ({code}):\n{text}", "ru": "💬 <b>Поддержка</b> ({code}):\n{text}"},
    "sup_closed": {"en": "✔️ Ticket {code} is closed. Write any time if you need more help.",
                   "ru": "✔️ Обращение {code} закрыто. Пишите, если понадобится помощь."},
    "sup_attach": {"en": "📎 Sent to support (ticket {code}).", "ru": "📎 Отправлено в поддержку ({code})."},

    # statuses to client
    "st_accepted": {"en": "✅ Your order {code} was accepted by {op}. We'll be in touch shortly.",
                    "ru": "✅ Ваша заявка {code} принята оператором {op}. Скоро свяжемся с вами."},
    "st_in_progress": {"en": "⏳ Your order {code} is in progress.", "ru": "⏳ Заявка {code} в работе."},
    "st_completed": {"en": "🏁 Your order {code} is completed. Thank you for choosing us!",
                     "ru": "🏁 Заявка {code} выполнена. Спасибо, что выбрали нас!"},
    "st_rejected": {"en": "⛔ Sorry, your order {code} could not be processed. Contact support for details.",
                    "ru": "⛔ К сожалению, заявку {code} выполнить не удалось. Подробности в поддержке."},
    "st_cancelled": {"en": "✖️ Your order {code} was cancelled.", "ru": "✖️ Заявка {code} отменена."},
    "note": {"en": "Note", "ru": "Комментарий"},
    "final_rate": {"en": "🔒 Final rate for your order {code}: {rate} {cur}/USDT",
                   "ru": "🔒 Итоговый курс по заявке {code}: {rate} {cur}/USDT"},
    "op_msg": {"en": "💬 <b>{code}</b> · {author}:\n{text}", "ru": "💬 <b>{code}</b> · {author}:\n{text}"},
    "meeting": {"en": "📌 <b>Meeting for {code}</b>\n🕒 {time}\n📍 {place}\nYour operator: {op}",
                "ru": "📌 <b>Встреча по заявке {code}</b>\n🕒 {time}\n📍 {place}\nВаш оператор: {op}"},
    "meeting_reminder": {"en": "⏰ Reminder: your meeting for {code} is at {time}\n📍 {place}",
                         "ru": "⏰ Напоминание: встреча по заявке {code} в {time}\n📍 {place}"},

    # reviews
    "rate_ask": {"en": "How was your experience with order {code}? Tap a star:",
                 "ru": "Как вам обслуживание по заявке {code}? Оцените:"},
    "rate_thanks": {"en": "Thank you for the {stars}! Want to add a comment? Just type it, or tap /skip.",
                    "ru": "Спасибо за оценку {stars}! Хотите добавить отзыв? Напишите его или нажмите /skip."},
    "review_saved": {"en": "🙏 Thanks, your review was saved.", "ru": "🙏 Спасибо, отзыв сохранён."},

    # referrals
    "ref_text": {"en": "🎁 <b>Invite friends</b>\n\nShare your personal link. {bonus}\n\n{link}\n\n"
                       "Friends joined: <b>{n}</b> · their completed orders: <b>{m}</b>",
                 "ru": "🎁 <b>Пригласите друзей</b>\n\nПоделитесь личной ссылкой. {bonus}\n\n{link}\n\n"
                       "Присоединилось друзей: <b>{n}</b> · выполненных заявок: <b>{m}</b>"},
    "ref_welcome": {"en": "🎁 You joined via a friend's invite.", "ru": "🎁 Вы пришли по приглашению друга."},

    "app_hint": {"en": "📱 Tap the button to open the order form:", "ru": "📱 Нажмите кнопку, чтобы открыть форму заявки:"},
    "app_btn": {"en": "Open order form", "ru": "Открыть форму"},
}

SERVICES_I18N = {
    "cash_withdrawal": {"en": "Cash withdrawal", "ru": "Выдача наличных"},
    "cash_to_usdt": {"en": "Cash → USDT", "ru": "Наличные → USDT"},
    "usdt_to_cash": {"en": "USDT → Cash", "ru": "USDT → Наличные"},
    "bill_payment": {"en": "Pay a bill abroad", "ru": "Оплата счетов за рубежом"},
    "bank_transfer": {"en": "Bank transfer abroad", "ru": "Банковский перевод за рубеж"},
}

REGIONS_I18N = {
    "Russia & CIS": {"en": "Russia & CIS", "ru": "Россия и СНГ"},
    "Europe": {"en": "Europe", "ru": "Европа"},
    "Middle East": {"en": "Middle East", "ru": "Ближний Восток"},
    "Asia": {"en": "Asia", "ru": "Азия"},
    "Americas": {"en": "Americas", "ru": "Америка"},
}

STATUS_I18N = {
    "new": {"en": "🆕 New", "ru": "🆕 Новая"},
    "accepted": {"en": "✅ Accepted", "ru": "✅ Принята"},
    "in_progress": {"en": "⏳ In progress", "ru": "⏳ В работе"},
    "completed": {"en": "🏁 Completed", "ru": "🏁 Выполнена"},
    "rejected": {"en": "⛔ Rejected", "ru": "⛔ Отклонена"},
    "cancelled": {"en": "✖️ Cancelled", "ru": "✖️ Отменена"},
}


def t(key: str, lang: str | None = "en", **kw):
    v = T[key].get(lang or "en") or T[key]["en"]
    return v.format(**kw) if kw and isinstance(v, str) else v


def svc(code: str, lang: str | None = "en") -> str:
    d = SERVICES_I18N.get(code, {})
    return d.get(lang or "en") or d.get("en") or code


def region(name: str, lang: str | None = "en") -> str:
    return REGIONS_I18N.get(name, {}).get(lang or "en", name)


def all_labels(key: str) -> set[str]:
    return set(T[key].values())
