"""SQLite storage. Plain sqlite3 keeps the demo dependency-free and easy to inspect."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id INTEGER UNIQUE,
    username TEXT,
    full_name TEXT,
    phone TEXT,
    kyc_status TEXT DEFAULT 'none',          -- none | pending | verified | rejected
    kyc_file TEXT,                           -- path under data/kyc
    daily_limit_usd REAL,
    blocked INTEGER DEFAULT 0,
    notes TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS countries (
    code TEXT PRIMARY KEY,                   -- ISO 3166 alpha-2
    name TEXT,
    flag TEXT,
    region TEXT,
    currency TEXT,                           -- local currency code
    active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS cities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    country_code TEXT REFERENCES countries(code),
    name TEXT,
    active INTEGER DEFAULT 1,
    note TEXT
);
CREATE TABLE IF NOT EXISTS rates (
    currency TEXT PRIMARY KEY,               -- units of currency per 1 USDT
    per_usdt REAL,
    fee_pct REAL,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    tg_username TEXT,
    active INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    client_id INTEGER REFERENCES clients(id),
    service TEXT,
    country_code TEXT,
    city_id INTEGER,
    amount REAL,
    currency TEXT,
    quote_rate REAL,                         -- indicative rate at the time of the order
    final_rate REAL,                         -- confirmed by operator
    fee_pct REAL,
    usd_value REAL,
    status TEXT DEFAULT 'new',               -- new | accepted | in_progress | completed | rejected | cancelled
    operator_id INTEGER,
    flags TEXT DEFAULT '',                   -- comma list: kyc_required, review_country, over_limit
    note TEXT,
    staff_msg_id INTEGER,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS order_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER,
    status TEXT,
    actor TEXT,
    note TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT UNIQUE,
    client_id INTEGER,
    subject TEXT,
    status TEXT DEFAULT 'open',              -- open | answered | closed
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS ticket_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id INTEGER,
    sender TEXT,                             -- client | staff
    author TEXT,
    text TEXT,
    created_at TEXT
);
-- maps a bot message in the staff group to the ticket/order it belongs to,
-- so staff can simply "reply" to it in Telegram
CREATE TABLE IF NOT EXISTS staff_links (
    msg_id INTEGER PRIMARY KEY,
    kind TEXT,
    ref_id INTEGER
);
CREATE TABLE IF NOT EXISTS location_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER,
    text TEXT,
    status TEXT DEFAULT 'new',               -- new | planned | added | declined
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS faq (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT,
    answer TEXT,
    sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT,
    action TEXT,
    entity TEXT,
    entity_id TEXT,
    details TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE,
    pw_hash TEXT,
    role TEXT DEFAULT 'operator',            -- owner | manager | operator
    tg_id INTEGER,                           -- if set, login needs a code sent by the bot (2FA)
    operator_id INTEGER,                     -- optional link to operators table
    active INTEGER DEFAULT 1,
    created_at TEXT,
    last_login TEXT
);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at);
CREATE INDEX IF NOT EXISTS idx_msgs_ticket ON ticket_messages(ticket_id);
"""

SERVICES = {
    "cash_withdrawal": ("💵", "Cash withdrawal"),
    "cash_to_usdt": ("🔁", "Cash → USDT"),
    "usdt_to_cash": ("💸", "USDT → Cash"),
    "bill_payment": ("🧾", "Pay a bill abroad"),
    "bank_transfer": ("🏦", "Bank transfer abroad"),
}

STATUSES = ["new", "accepted", "in_progress", "completed", "rejected", "cancelled"]
STATUS_LABELS = {
    "new": "🆕 New",
    "accepted": "✅ Accepted",
    "in_progress": "⏳ In progress",
    "completed": "🏁 Completed",
    "rejected": "⛔ Rejected",
    "cancelled": "✖️ Cancelled",
}


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


_conn: sqlite3.Connection | None = None


def get() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        _conn = connect()
    return _conn


@contextmanager
def tx():
    conn = get()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


# columns added after v1; applied to existing databases on start
MIGRATIONS = [
    ("clients", "lang", "TEXT DEFAULT 'en'"),
    ("clients", "ref_by", "INTEGER"),
    ("clients", "ref_code", "TEXT"),
    ("orders", "meet_place", "TEXT"),
    ("orders", "meet_time", "TEXT"),
    ("orders", "meet_reminded", "INTEGER DEFAULT 0"),
    ("orders", "rating", "INTEGER"),
    ("orders", "review", "TEXT"),
    ("orders", "stale_alerted", "INTEGER DEFAULT 0"),
    ("orders", "source", "TEXT DEFAULT 'bot'"),
    ("orders", "completed_at", "TEXT"),
    ("rates", "mode", "TEXT DEFAULT 'manual'"),   # manual | live
    ("rates", "market", "REAL"),                  # last market rate per 1 USD(T)
    ("rates", "markup_pct", "REAL DEFAULT 1.0"),  # our spread vs market
    ("operators", "on_shift", "INTEGER DEFAULT 0"),
    ("operators", "shift_started", "TEXT"),
    ("faq", "question_ru", "TEXT"),
    ("faq", "answer_ru", "TEXT"),
]


def init():
    get().executescript(SCHEMA)
    for table, col, decl in MIGRATIONS:
        cols = [r["name"] for r in get().execute(f"PRAGMA table_info({table})")]
        if col not in cols:
            get().execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
    get().commit()


def q(sql: str, params=()) -> list[sqlite3.Row]:
    return get().execute(sql, params).fetchall()


def q1(sql: str, params=()):
    return get().execute(sql, params).fetchone()


def ex(sql: str, params=()) -> int:
    with tx() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


# ---------- settings ----------

def setting(key: str, default=None):
    r = q1("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


def set_setting(key: str, value):
    ex("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
       (key, str(value)))


def staff_chat_id():
    v = setting("staff_chat_id") or config.STAFF_CHAT_ID
    return int(v) if v else None


# ---------- audit ----------

def audit(actor: str, action: str, entity: str, entity_id, details: str = ""):
    ex("INSERT INTO audit_log(actor,action,entity,entity_id,details,created_at) VALUES(?,?,?,?,?,?)",
       (actor, action, entity, str(entity_id), details, now()))


# ---------- clients ----------

def upsert_client(tg_id: int, username: str | None, full_name: str, lang: str | None = None) -> sqlite3.Row:
    r = q1("SELECT * FROM clients WHERE tg_id=?", (tg_id,))
    if r:
        ex("UPDATE clients SET username=?, full_name=? WHERE id=?", (username, full_name, r["id"]))
    else:
        import secrets
        ex("INSERT INTO clients(tg_id,username,full_name,daily_limit_usd,created_at,ref_code,lang) "
           "VALUES(?,?,?,?,?,?,?)",
           (tg_id, username, full_name, config.DEFAULT_DAILY_LIMIT_USD, now(), secrets.token_hex(4), lang or "en"))
    return q1("SELECT * FROM clients WHERE tg_id=?", (tg_id,))


def client_by_tg(tg_id: int):
    return q1("SELECT * FROM clients WHERE tg_id=?", (tg_id,))


def client_label(c) -> str:
    if c is None:
        return "unknown"
    if c["username"]:
        return f"@{c['username']}"
    return c["full_name"] or f"client #{c['id']}"


# ---------- orders ----------

def next_code(prefix: str, table: str) -> str:
    r = q1(f"SELECT COALESCE(MAX(id),0)+1 AS n FROM {table}")
    return f"{prefix}-{1000 + r['n']}"


def quote(currency: str, amount: float):
    """Return (rate per USDT, fee %, USD value) using the indicative rate table."""
    r = q1("SELECT * FROM rates WHERE currency=?", (currency,))
    if not r:
        return None, None, None
    usd = amount / r["per_usdt"] if r["per_usdt"] else None
    return r["per_usdt"], r["fee_pct"], round(usd, 2) if usd is not None else None


def client_usd_today(client_id: int) -> float:
    r = q1("""SELECT COALESCE(SUM(usd_value),0) s FROM orders
              WHERE client_id=? AND date(created_at)=date('now') AND status NOT IN ('rejected','cancelled')""",
           (client_id,))
    return r["s"]


def compliance_flags(client, country_code: str, usd_value: float | None) -> list[str]:
    flags = []
    usd = usd_value or 0
    if usd >= config.KYC_THRESHOLD_USD and client["kyc_status"] != "verified":
        flags.append("kyc_required")
    if country_code in config.REVIEW_COUNTRIES:
        flags.append("review_country")
    limit = client["daily_limit_usd"] or config.DEFAULT_DAILY_LIMIT_USD
    if client_usd_today(client["id"]) + usd > limit:
        flags.append("over_limit")
    return flags


def create_order(client, service, country_code, city_id, amount, currency, actor="client",
                 source="bot") -> sqlite3.Row:
    rate, fee, usd = quote(currency, amount)
    flags = compliance_flags(client, country_code, usd)
    code = next_code("ORD", "orders")
    ts = now()
    oid = ex("""INSERT INTO orders(code,client_id,service,country_code,city_id,amount,currency,quote_rate,fee_pct,
                usd_value,status,flags,created_at,updated_at,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
             (code, client["id"], service, country_code, city_id, amount, currency, rate, fee, usd, "new",
              ",".join(flags), ts, ts, source))
    ex("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
       (oid, "new", actor, "Order created" + (f" · flags: {', '.join(flags)}" if flags else ""), ts))
    audit(actor, "order.create", "order", code, f"{amount} {currency} {service}")
    return get_order(oid)


def get_order(oid: int):
    return q1("""SELECT o.*, c.username, c.full_name, c.tg_id, c.kyc_status, c.lang, ci.name AS city_name,
                 co.name AS country_name, co.flag AS country_flag, op.name AS operator_name
                 FROM orders o LEFT JOIN clients c ON c.id=o.client_id
                 LEFT JOIN cities ci ON ci.id=o.city_id
                 LEFT JOIN countries co ON co.code=o.country_code
                 LEFT JOIN operators op ON op.id=o.operator_id WHERE o.id=?""", (oid,))


def get_order_by_code(code: str):
    r = q1("SELECT id FROM orders WHERE code=?", (code.upper(),))
    return get_order(r["id"]) if r else None


def set_order_status(oid: int, status: str, actor: str, note: str = ""):
    ts = now()
    ex("UPDATE orders SET status=?, updated_at=? WHERE id=?", (status, ts, oid))
    if status == "completed":
        ex("UPDATE orders SET completed_at=? WHERE id=?", (ts, oid))
    ex("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
       (oid, status, actor, note, ts))
    audit(actor, "order.status", "order", oid, status + (f" · {note}" if note else ""))


def assign_order(oid: int, operator_id: int, actor: str):
    op = q1("SELECT * FROM operators WHERE id=?", (operator_id,))
    ex("UPDATE orders SET operator_id=?, updated_at=? WHERE id=?", (operator_id, now(), oid))
    ex("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
       (oid, get_order(oid)["status"], actor, f"Assigned to {op['name'] if op else operator_id}", now()))
    audit(actor, "order.assign", "order", oid, op["name"] if op else str(operator_id))


def order_summary(o, lang: str | None = None) -> str:
    """Order card text. lang=None gives the English staff version."""
    from . import i18n
    L = lang or "en"
    ru = L == "ru"
    emoji = SERVICES.get(o["service"], ("•", ""))[0]
    lines = [
        f"<b>{o['code']}</b> · {emoji} {i18n.svc(o['service'], L)}",
        f"📍 {o['country_flag'] or ''} {o['country_name'] or o['country_code']}, {o['city_name'] or '-'}",
        f"💰 {fmt_amount(o['amount'])} {o['currency']}",
    ]
    if o["quote_rate"]:
        lines.append(("📈 Ориентир: " if ru else "📈 Indicative: ") +
                     f"{o['quote_rate']:g} {o['currency']}/USDT · {'комиссия' if ru else 'fee'} {o['fee_pct']:g}%"
                     f" · ≈ ${fmt_amount(o['usd_value'])}")
    if o["final_rate"]:
        lines.append(("🔒 Итоговый курс: " if ru else "🔒 Final rate: ") + f"{o['final_rate']:g} {o['currency']}/USDT")
    lines.append(("Статус: " if ru else "Status: ") + i18n.STATUS_I18N.get(o["status"], {}).get(L, o["status"]))
    if o["operator_name"]:
        lines.append(("👤 Оператор: " if ru else "👤 Operator: ") + o["operator_name"])
    if o["meet_place"] or o["meet_time"]:
        lines.append(("📌 Встреча: " if ru else "📌 Meeting: ") + f"{o['meet_time'] or ''} {o['meet_place'] or ''}".strip())
    if o["rating"]:
        lines.append("⭐" * o["rating"])
    return "\n".join(lines)


def fmt_amount(v) -> str:
    if v is None:
        return "-"
    return f"{v:,.2f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v):,}"


# ---------- tickets ----------

def open_ticket_for(client_id: int):
    return q1("SELECT * FROM tickets WHERE client_id=? AND status!='closed' ORDER BY id DESC LIMIT 1", (client_id,))


def create_ticket(client_id: int, subject: str) -> sqlite3.Row:
    code = next_code("SUP", "tickets")
    ts = now()
    tid = ex("INSERT INTO tickets(code,client_id,subject,status,created_at,updated_at) VALUES(?,?,?,?,?,?)",
             (code, client_id, subject[:80], "open", ts, ts))
    audit("client", "ticket.create", "ticket", code, subject[:80])
    return q1("SELECT * FROM tickets WHERE id=?", (tid,))


def add_ticket_message(ticket_id: int, sender: str, author: str, text: str):
    ts = now()
    ex("INSERT INTO ticket_messages(ticket_id,sender,author,text,created_at) VALUES(?,?,?,?,?)",
       (ticket_id, sender, author, text, ts))
    status = "open" if sender == "client" else "answered"
    ex("UPDATE tickets SET status=?, updated_at=? WHERE id=? AND status!='closed'", (status, ts, ticket_id))


def link_staff_msg(msg_id: int, kind: str, ref_id: int):
    ex("INSERT OR REPLACE INTO staff_links(msg_id,kind,ref_id) VALUES(?,?,?)", (msg_id, kind, ref_id))


def staff_link(msg_id: int):
    return q1("SELECT * FROM staff_links WHERE msg_id=?", (msg_id,))
