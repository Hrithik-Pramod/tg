"""Sample data so the dashboard looks alive during the demo.

Run:  python -m app.seed          (adds data only if the database is empty)
      python -m app.seed --reset  (wipes the database and re-seeds)

All rates here are MOCK numbers for demonstration only.
"""
import random
import sys
from datetime import datetime, timedelta, timezone

from . import config, db

# code, name, flag, region, local currency, [cities]
COUNTRIES = [
    ("RU", "Russia", "🇷🇺", "Russia & CIS", "RUB", ["Moscow", "Saint Petersburg", "Kazan", "Novosibirsk"]),
    ("KZ", "Kazakhstan", "🇰🇿", "Russia & CIS", "KZT", ["Almaty", "Astana"]),
    ("UZ", "Uzbekistan", "🇺🇿", "Russia & CIS", "UZS", ["Tashkent", "Samarkand"]),
    ("KG", "Kyrgyzstan", "🇰🇬", "Russia & CIS", "KGS", ["Bishkek"]),
    ("TJ", "Tajikistan", "🇹🇯", "Russia & CIS", "TJS", ["Dushanbe"]),
    ("GE", "Georgia", "🇬🇪", "Russia & CIS", "GEL", ["Tbilisi", "Batumi"]),
    ("AM", "Armenia", "🇦🇲", "Russia & CIS", "AMD", ["Yerevan"]),
    ("AZ", "Azerbaijan", "🇦🇿", "Russia & CIS", "AZN", ["Baku"]),
    ("BY", "Belarus", "🇧🇾", "Russia & CIS", "BYN", ["Minsk"]),
    ("MD", "Moldova", "🇲🇩", "Russia & CIS", "MDL", ["Chișinău"]),
    ("GB", "United Kingdom", "🇬🇧", "Europe", "GBP", ["London", "Manchester"]),
    ("DE", "Germany", "🇩🇪", "Europe", "EUR", ["Berlin", "Munich", "Frankfurt"]),
    ("FR", "France", "🇫🇷", "Europe", "EUR", ["Paris", "Nice"]),
    ("ES", "Spain", "🇪🇸", "Europe", "EUR", ["Madrid", "Barcelona", "Valencia"]),
    ("IT", "Italy", "🇮🇹", "Europe", "EUR", ["Rome", "Milan"]),
    ("PT", "Portugal", "🇵🇹", "Europe", "EUR", ["Lisbon", "Porto"]),
    ("NL", "Netherlands", "🇳🇱", "Europe", "EUR", ["Amsterdam"]),
    ("BE", "Belgium", "🇧🇪", "Europe", "EUR", ["Brussels"]),
    ("AT", "Austria", "🇦🇹", "Europe", "EUR", ["Vienna"]),
    ("CH", "Switzerland", "🇨🇭", "Europe", "CHF", ["Zurich", "Geneva"]),
    ("CZ", "Czechia", "🇨🇿", "Europe", "CZK", ["Prague"]),
    ("PL", "Poland", "🇵🇱", "Europe", "PLN", ["Warsaw", "Kraków"]),
    ("HU", "Hungary", "🇭🇺", "Europe", "HUF", ["Budapest"]),
    ("RO", "Romania", "🇷🇴", "Europe", "RON", ["Bucharest"]),
    ("BG", "Bulgaria", "🇧🇬", "Europe", "EUR", ["Sofia", "Varna"]),
    ("GR", "Greece", "🇬🇷", "Europe", "EUR", ["Athens", "Thessaloniki"]),
    ("CY", "Cyprus", "🇨🇾", "Europe", "EUR", ["Limassol", "Larnaca"]),
    ("RS", "Serbia", "🇷🇸", "Europe", "RSD", ["Belgrade", "Novi Sad"]),
    ("ME", "Montenegro", "🇲🇪", "Europe", "EUR", ["Budva", "Podgorica"]),
    ("HR", "Croatia", "🇭🇷", "Europe", "EUR", ["Zagreb", "Split"]),
    ("SI", "Slovenia", "🇸🇮", "Europe", "EUR", ["Ljubljana"]),
    ("LV", "Latvia", "🇱🇻", "Europe", "EUR", ["Riga"]),
    ("LT", "Lithuania", "🇱🇹", "Europe", "EUR", ["Vilnius"]),
    ("EE", "Estonia", "🇪🇪", "Europe", "EUR", ["Tallinn"]),
    ("FI", "Finland", "🇫🇮", "Europe", "EUR", ["Helsinki"]),
    ("IE", "Ireland", "🇮🇪", "Europe", "EUR", ["Dublin"]),
    ("SE", "Sweden", "🇸🇪", "Europe", "SEK", ["Stockholm"]),
    ("TR", "Turkey", "🇹🇷", "Middle East", "TRY", ["Istanbul", "Antalya", "Alanya"]),
    ("AE", "UAE", "🇦🇪", "Middle East", "AED", ["Dubai", "Abu Dhabi"]),
    ("IL", "Israel", "🇮🇱", "Middle East", "ILS", ["Tel Aviv", "Haifa"]),
    ("EG", "Egypt", "🇪🇬", "Middle East", "EGP", ["Cairo", "Hurghada", "Sharm El Sheikh"]),
    ("SA", "Saudi Arabia", "🇸🇦", "Middle East", "SAR", ["Riyadh"]),
    ("QA", "Qatar", "🇶🇦", "Middle East", "QAR", ["Doha"]),
    ("CN", "China", "🇨🇳", "Asia", "CNY", ["Beijing", "Shanghai", "Guangzhou"]),
    ("KR", "South Korea", "🇰🇷", "Asia", "KRW", ["Seoul", "Busan"]),
    ("TH", "Thailand", "🇹🇭", "Asia", "THB", ["Bangkok", "Phuket", "Pattaya"]),
    ("VN", "Vietnam", "🇻🇳", "Asia", "VND", ["Ho Chi Minh City", "Nha Trang"]),
    ("ID", "Indonesia", "🇮🇩", "Asia", "IDR", ["Bali (Denpasar)", "Jakarta"]),
    ("MY", "Malaysia", "🇲🇾", "Asia", "MYR", ["Kuala Lumpur"]),
    ("SG", "Singapore", "🇸🇬", "Asia", "SGD", ["Singapore"]),
    ("JP", "Japan", "🇯🇵", "Asia", "JPY", ["Tokyo"]),
    ("IN", "India", "🇮🇳", "Asia", "INR", ["Goa", "Mumbai"]),
    ("LK", "Sri Lanka", "🇱🇰", "Asia", "LKR", ["Colombo"]),
    ("US", "United States", "🇺🇸", "Americas", "USD", ["New York", "Miami", "Los Angeles"]),
    ("CA", "Canada", "🇨🇦", "Americas", "CAD", ["Toronto", "Vancouver"]),
    ("MX", "Mexico", "🇲🇽", "Americas", "MXN", ["Cancún", "Mexico City"]),
    ("AR", "Argentina", "🇦🇷", "Americas", "ARS", ["Buenos Aires"]),
    ("BR", "Brazil", "🇧🇷", "Americas", "BRL", ["São Paulo", "Rio de Janeiro"]),
    ("NO", "Norway", "🇳🇴", "Europe", "NOK", ["Oslo"]),
    ("DK", "Denmark", "🇩🇰", "Europe", "DKK", ["Copenhagen"]),
    ("SK", "Slovakia", "🇸🇰", "Europe", "EUR", ["Bratislava"]),
]

# MOCK indicative rates: units of currency per 1 USDT, and fee %. Not real market data.
RATES = {
    "USDT": (1.0, 0.0), "USD": (1.0, 1.5), "EUR": (0.93, 1.5), "GBP": (0.79, 1.5), "CHF": (0.88, 1.8),
    "RUB": (92.0, 2.5), "KZT": (480.0, 2.0), "UZS": (12700.0, 2.0), "KGS": (87.0, 2.0), "TJS": (10.9, 2.5),
    "GEL": (2.7, 1.8), "AMD": (395.0, 1.8), "AZN": (1.7, 1.8), "BYN": (3.25, 2.5), "MDL": (17.8, 2.0),
    "CZK": (23.2, 1.5), "PLN": (3.95, 1.5), "HUF": (360.0, 1.8), "RON": (4.6, 1.8), "RSD": (108.0, 2.0),
    "SEK": (10.4, 1.5), "NOK": (10.6, 1.5), "DKK": (6.9, 1.5), "TRY": (34.5, 2.0), "AED": (3.67, 1.2),
    "ILS": (3.7, 1.5), "EGP": (49.0, 2.5), "SAR": (3.75, 1.2), "QAR": (3.64, 1.2), "CNY": (7.2, 1.8),
    "KRW": (1380.0, 1.5), "THB": (34.0, 1.5), "VND": (25400.0, 2.0), "IDR": (15900.0, 2.0),
    "MYR": (4.5, 1.5), "SGD": (1.34, 1.2), "JPY": (150.0, 1.5), "INR": (84.0, 2.0), "LKR": (300.0, 2.5),
    "CAD": (1.37, 1.5), "MXN": (18.5, 2.0), "ARS": (1050.0, 3.0), "BRL": (5.6, 2.0),
}

OPERATORS = [("Alex (Moscow desk)", "alex_ops"), ("Maria (EU desk)", "maria_ops"),
             ("Timur (CIS desk)", "timur_ops"), ("Lina (Asia desk)", "lina_ops")]

FAQ_RU = [
    ("Как оформить заявку?", "Нажмите 💱 Новая заявка, выберите услугу, страну, город и сумму. Номер заявки придёт "
     "сразу, итоговый курс подтвердит оператор."),
    ("Курс в боте окончательный?", "Нет, курс ориентировочный. Итоговый курс оператор подтверждает перед сделкой."),
    ("Сколько времени занимает выдача наличных?", "Обычно в тот же день в крупных городах. Оператор сообщит "
     "точное время и место встречи."),
    ("Зачем нужен документ?", "Для крупных сумм мы обязаны проверить личность (KYC). Загрузите фото паспорта "
     "через 🪪 Верификация."),
    ("В каких странах вы работаете?", "В 60+ странах. Нажмите 📍 Локации, чтобы увидеть список или предложить город."),
    ("Как связаться с поддержкой?", "Нажмите 💬 Поддержка и напишите вопрос. Менеджер ответит в этом чате."),
]

# currencies that follow the market by default (others are manual); markup % is our spread
LIVE_DEFAULT = {"USD", "EUR", "GBP", "RUB", "TRY", "AED", "THB", "KZT", "GEL", "CNY", "PLN", "CZK"}

REVIEWS = ["Fast and polite, thank you!", "Courier was on time.", "Good rate, will use again.",
           "Всё отлично, спасибо!", "Быстро и удобно.", "Waited a bit longer than expected.",
           "Operator was very helpful.", "Курс чуть хуже, чем ожидал."]

FAQ = [
    ("How do I place an order?", "Tap 💱 New order, choose the service, country, city and amount. "
     "You get a ticket number right away and an operator confirms the final rate."),
    ("Are the rates in the bot final?", "No. Rates in the bot are indicative. An operator confirms "
     "the final rate before the deal."),
    ("How long does a cash withdrawal take?", "Usually the same day in major cities. "
     "Your operator tells you the exact time and meeting point."),
    ("Why do you ask for an ID?", "For larger amounts we are required to verify your identity (KYC). "
     "Upload a photo of your passport via 🪪 Verify ID."),
    ("Which countries do you work in?", "60+ countries. Tap 📍 Locations to see the full list, "
     "or request a new city."),
    ("How do I contact support?", "Tap 💬 Support and type your question. A manager replies here in the chat."),
]

FIRST = ["Ivan", "Olga", "Dmitry", "Anna", "Sergey", "Elena", "Aziz", "Nodira", "Giorgi", "Nino", "Arman",
         "Aigerim", "Pavel", "Yulia", "Max", "Sofia", "Omar", "Leila", "Andrei", "Kate", "Rustam", "Dana",
         "Viktor", "Irina", "Timur", "Alina", "Mark", "Eva", "Murat", "Zarina"]
LAST = ["Petrov", "Ivanova", "Sokolov", "Karimov", "Beridze", "Nurlanov", "Smirnova", "Volkov", "Aliyev",
        "Kim", "Novak", "Rahimova", "Orlov", "Popova", "Hasanov"]

TICKET_SAMPLES = [
    ("Where is my courier?", ["Hi, my order was accepted but where do I meet the courier?",
                              "Hello! The courier will message you 30 minutes before arrival."]),
    ("Rate question", ["Why is the final rate different from the bot?",
                       "The rate in the bot is indicative. The final rate is fixed when the operator accepts."]),
    ("Need a new city", ["Do you work in Valencia?", "Yes, Valencia is available. You can order now."]),
    ("Large amount", ["I need to withdraw 15,000 EUR in Barcelona, is that possible?"]),
    ("Bill payment", ["Can you pay my apartment rent in Dubai for me?"]),
    ("Transfer status", ["My bank transfer is still not received, can you check?",
                         "Checking with the bank now, will update you within an hour."]),
]

LOC_REQUESTS = ["Bali, Ubud please", "Phuket Patong", "Tenerife, Spain", "Kraków more points", "Da Nang Vietnam",
                "Sochi", "Hong Kong", "Cape Town", "Mallorca", "Lisbon, Cascais"]


def _ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def seed_reference():
    """Countries, cities, rates, operators, FAQ. Safe to run on every start."""
    if db.q1("SELECT COUNT(*) n FROM countries")["n"]:
        upgrade_v2()
        return
    with db.tx() as c:
        for code, name, flag, region, cur, cities in COUNTRIES:
            c.execute("INSERT INTO countries(code,name,flag,region,currency,active) VALUES(?,?,?,?,?,1)",
                      (code, name, flag, region, cur))
            for city in cities:
                c.execute("INSERT INTO cities(country_code,name,active) VALUES(?,?,1)", (code, city))
        for cur, (per, fee) in RATES.items():
            live = cur in LIVE_DEFAULT
            market = per if live else None
            client = round(per * 0.99, 6) if live else per
            c.execute("INSERT INTO rates(currency,per_usdt,fee_pct,updated_at,mode,market,markup_pct) VALUES(?,?,?,?,?,?,?)",
                      (cur, client, fee, db.now(), "live" if live else "manual", market, 1.0 if cur != "USDT" else 0.0))
        for i, (name, user) in enumerate(OPERATORS):
            c.execute("INSERT INTO operators(name,tg_username,active,on_shift,shift_started) VALUES(?,?,1,?,?)",
                      (name, user, 1 if i < 3 else 0, db.now() if i < 3 else None))
        for i, ((qq, a), (qr, ar)) in enumerate(zip(FAQ, FAQ_RU)):
            c.execute("INSERT INTO faq(question,answer,sort,question_ru,answer_ru) VALUES(?,?,?,?,?)", (qq, a, i, qr, ar))


def upgrade_v2():
    """Databases created by the first demo version: add Russian FAQ and default live currencies once."""
    if db.setting("v2_upgraded"):
        return
    for (qq, _), (qr, ar) in zip(FAQ, FAQ_RU):
        db.ex("UPDATE faq SET question_ru=?, answer_ru=? WHERE question=? AND question_ru IS NULL", (qr, ar, qq))
    for cur in LIVE_DEFAULT:
        db.ex("UPDATE rates SET mode='live', markup_pct=1.0, market=per_usdt, per_usdt=round(per_usdt*0.99, 6) "
              "WHERE currency=? AND mode IS NOT 'live'",
              (cur,))
    db.ex("UPDATE rates SET markup_pct=0 WHERE currency='USDT'")
    db.ex("UPDATE orders SET stale_alerted=1 WHERE created_at < datetime('now','-1 hour')")
    db.ex("UPDATE clients SET ref_code=lower(hex(randomblob(4))) WHERE ref_code IS NULL")
    db.set_setting("v2_upgraded", "1")


def seed_demo(days: int = 30, rnd: random.Random | None = None):
    """Fake clients, orders, tickets and requests spread over the last `days` days."""
    rnd = rnd or random.Random(42)
    now = datetime.now(timezone.utc)
    conn = db.get()

    # clients
    client_ids = []
    for i in range(70):
        fn = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
        uname = fn.lower().replace(" ", "_") + str(rnd.randint(1, 99))
        kyc = rnd.choices(["verified", "none", "pending", "rejected"], [55, 30, 10, 5])[0]
        created = now - timedelta(days=rnd.randint(days, days + 120))
        lang = rnd.choices(["ru", "en"], [65, 35])[0]
        ref_by = rnd.choice(client_ids) if client_ids and rnd.random() < 0.25 else None
        cur = conn.execute(
            "INSERT INTO clients(tg_id,username,full_name,kyc_status,daily_limit_usd,created_at,lang,ref_code,ref_by) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (-(100000 + i), uname, fn, kyc, config.DEFAULT_DAILY_LIMIT_USD, _ts(created), lang,
             f"demo{i:04d}", ref_by))
        client_ids.append(cur.lastrowid)

    cities = db.q("SELECT ci.id, ci.country_code, co.currency, co.region FROM cities ci "
                  "JOIN countries co ON co.code=ci.country_code")
    # make some countries busier than others so the charts have shape
    weights = []
    for c in cities:
        w = {"RU": 9, "TR": 7, "AE": 7, "TH": 6, "GE": 5, "KZ": 4, "ES": 4, "DE": 4, "CY": 3, "ME": 3,
             "RS": 3, "AM": 3, "ID": 3}.get(c["country_code"], 1)
        weights.append(w)

    services = list(db.SERVICES.keys())
    svc_w = [30, 25, 25, 10, 10]
    ops = [r["id"] for r in db.q("SELECT id FROM operators")]

    order_no = 0
    for d in range(days, -1, -1):
        n = rnd.randint(8, 16) + (days - d) // 4  # gentle growth trend
        for _ in range(n):
            # spread across the 24h window that ends `d` days ago, so "last 24h" always has data
            created = now - timedelta(days=d, minutes=rnd.randint(1, 1439), seconds=rnd.randint(0, 59))
            city = rnd.choices(cities, weights)[0]
            svc = rnd.choices(services, svc_w)[0]
            if svc == "usdt_to_cash" or svc == "cash_to_usdt":
                currency = rnd.choice([city["currency"], "USDT", city["currency"]])
            else:
                currency = rnd.choice([city["currency"], city["currency"], "USD", "EUR"])
            usd = round(rnd.lognormvariate(6.6, 0.8), -1)  # mostly a few hundred to a few thousand
            per, fee = RATES.get(currency, (1.0, 1.5))
            amount = round(usd * per, -1 if per > 10 else 0) or usd
            usd_value = round(amount / per, 2)
            # status: recent orders are more likely still open
            if d == 0:
                status = rnd.choices(["new", "accepted", "in_progress", "completed", "rejected"], [30, 20, 25, 20, 5])[0]
            elif d <= 2:
                status = rnd.choices(["accepted", "in_progress", "completed", "rejected", "cancelled"], [5, 10, 75, 5, 5])[0]
            else:
                status = rnd.choices(["completed", "rejected", "cancelled"], [88, 6, 6])[0]
            client = rnd.choice(client_ids)
            kyc = db.q1("SELECT kyc_status FROM clients WHERE id=?", (client,))["kyc_status"]
            flags = []
            if usd_value >= config.KYC_THRESHOLD_USD and kyc != "verified":
                flags.append("kyc_required")
            op = rnd.choice(ops) if status != "new" else None
            order_no += 1
            code = f"ORD-{1000 + order_no}"
            final = round(per * (1 + rnd.uniform(-0.004, 0.004)), 4) if status in ("in_progress", "completed") else None
            updated = created + timedelta(minutes=rnd.randint(5, 240))
            if updated > now:
                updated = now
            cur = conn.execute(
                """INSERT INTO orders(code,client_id,service,country_code,city_id,amount,currency,quote_rate,final_rate,
                   fee_pct,usd_value,status,operator_id,flags,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (code, client, svc, city["country_code"], city["id"], amount, currency, per, final, fee, usd_value,
                 status, op, ",".join(flags), _ts(created), _ts(updated)))
            oid = cur.lastrowid
            source = "webapp" if rnd.random() < 0.3 else "bot"
            rating = review = None
            if status == "completed" and rnd.random() < 0.55:
                rating = rnd.choices([5, 4, 3, 2, 1], [62, 24, 8, 4, 2])[0]
                review = rnd.choice(REVIEWS) if rnd.random() < 0.35 else None
            meet_t = meet_p = None
            if status in ("accepted", "in_progress") and svc in ("cash_withdrawal", "usdt_to_cash", "cash_to_usdt"):
                meet_t = (now + timedelta(hours=rnd.randint(1, 20))).strftime("%Y-%m-%d %H:00")
                meet_p = rnd.choice(["Hotel lobby", "Shopping mall, main entrance", "Our office", "Café near metro"])
            conn.execute("UPDATE orders SET source=?, rating=?, review=?, completed_at=?, meet_time=?, meet_place=?, "
                         "stale_alerted=1 WHERE id=?",
                         (source, rating, review, _ts(updated) if status == "completed" else None, meet_t, meet_p, oid))
            # event trail
            conn.execute("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
                         (oid, "new", "client", "Order created via bot", _ts(created)))
            trail = {"accepted": ["accepted"], "in_progress": ["accepted", "in_progress"],
                     "completed": ["accepted", "in_progress", "completed"], "rejected": ["rejected"],
                     "cancelled": ["accepted", "cancelled"]}.get(status, [])
            step_t = created
            opname = db.q1("SELECT name FROM operators WHERE id=?", (op,))["name"] if op else "staff"
            for st in trail:
                step_t = min(step_t + timedelta(minutes=rnd.randint(3, 60)), updated)
                conn.execute("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
                             (oid, st, opname, "", _ts(step_t)))

    # tickets
    for i in range(18):
        subj, msgs = rnd.choice(TICKET_SAMPLES)
        client = rnd.choice(client_ids)
        created = now - timedelta(days=rnd.randint(0, 10), hours=rnd.randint(0, 20))
        status = "closed" if i < 9 else ("answered" if len(msgs) > 1 else "open")
        if len(msgs) == 1:
            status = "open"
        cur = conn.execute("INSERT INTO tickets(code,client_id,subject,status,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                           (f"SUP-{1001 + i}", client, subj, status, _ts(created), _ts(created + timedelta(minutes=20))))
        tid = cur.lastrowid
        for j, m in enumerate(msgs):
            sender = "client" if j % 2 == 0 else "staff"
            author = "client" if sender == "client" else rnd.choice(OPERATORS)[0]
            conn.execute("INSERT INTO ticket_messages(ticket_id,sender,author,text,created_at) VALUES(?,?,?,?,?)",
                         (tid, sender, author, m, _ts(created + timedelta(minutes=8 * j))))

    for i, t in enumerate(LOC_REQUESTS):
        conn.execute("INSERT INTO location_requests(client_id,text,status,created_at) VALUES(?,?,?,?)",
                     (rnd.choice(client_ids), t, rnd.choice(["new", "new", "planned", "added"]),
                      _ts(now - timedelta(days=rnd.randint(0, 20)))))

    conn.execute("INSERT INTO audit_log(actor,action,entity,entity_id,details,created_at) VALUES(?,?,?,?,?,?)",
                 ("system", "seed", "database", "-", "Sample data loaded", db.now()))
    conn.commit()


def main():
    reset = "--reset" in sys.argv
    if reset and config.DB_PATH.exists():
        db.get().close()
        db._conn = None
        for suffix in ("", "-wal", "-shm"):
            p = config.DB_PATH.with_name(config.DB_PATH.name + suffix)
            if p.exists():
                p.unlink()
    db.init()
    seed_reference()
    if db.q1("SELECT COUNT(*) n FROM orders")["n"] == 0:
        seed_demo()
        print("Sample data loaded.")
    else:
        print("Database already has orders, skipped sample data (use --reset to start over).")


if __name__ == "__main__":
    main()
