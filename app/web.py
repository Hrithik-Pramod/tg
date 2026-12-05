"""Owner / operator web dashboard (FastAPI + Jinja2, server-rendered, no build step)."""
import csv
import io
import json
import random
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from . import bot, config, db, seed

HERE = Path(__file__).parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    seed.seed_reference()
    if db.q1("SELECT COUNT(*) n FROM orders")["n"] == 0:
        seed.seed_demo()
    await bot.start_bot()
    yield
    await bot.stop_bot()


app = FastAPI(title=f"{config.BRAND_NAME} Admin", lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=config.SECRET_KEY, max_age=60 * 60 * 12)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.globals.update(
    brand=config.BRAND_NAME, SERVICES=db.SERVICES, STATUSES=db.STATUSES, STATUS_LABELS=db.STATUS_LABELS,
    fmt=db.fmt_amount, config=config)


def money(v):
    return f"${v:,.0f}" if v is not None else "-"


templates.env.filters["money"] = money
templates.env.filters["fmt"] = db.fmt_amount


def nice_step(mx: float) -> float:
    """A round axis step so that 4 steps cover mx (1, 2, 2.5, 5 x 10^n)."""
    import math
    raw = max(mx, 1) / 4
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


templates.env.filters["nice_step"] = nice_step


class NeedLogin(Exception):
    pass


@app.exception_handler(NeedLogin)
async def _need_login(request: Request, exc: NeedLogin):
    return RedirectResponse("/login", status_code=303)


def user(request: Request) -> str:
    u = request.session.get("user")
    if not u:
        raise NeedLogin()
    return u


def render(request: Request, name: str, **ctx):
    ctx.setdefault("active", name.split(".")[0])
    ctx["user"] = request.session.get("user")
    ctx["flash"] = request.session.pop("flash", None)
    ctx["bot_on"] = bot.is_running()
    ctx["bot_username"] = db.setting("bot_username")
    ctx["staff_chat"] = db.staff_chat_id()
    return templates.TemplateResponse(request, name, ctx)


def flash(request: Request, msg: str, kind: str = "ok"):
    request.session["flash"] = {"msg": msg, "kind": kind}


def back(request: Request, default: str = "/"):
    return RedirectResponse(request.headers.get("referer") or default, status_code=303)


def delivery_note(sent: bool) -> str:
    if sent:
        return " Client notified in Telegram."
    return " (Client not notified: sample client or bot offline.)"


# ------------------------------------------------------------------ auth

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return render(request, "login.html")


@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    if secrets.compare_digest(username, config.ADMIN_USERNAME) and \
            secrets.compare_digest(password, config.ADMIN_PASSWORD):
        request.session["user"] = username
        db.audit(username, "admin.login", "admin", username)
        return RedirectResponse("/", status_code=303)
    flash(request, "Wrong username or password", "err")
    return RedirectResponse("/login", status_code=303)


@app.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


# ------------------------------------------------------------------ overview

def _daily_series(days: int = 30):
    rows = db.q(f"""SELECT date(created_at,'localtime') d, COUNT(*) n,
                    COALESCE(SUM(CASE WHEN status='completed' THEN usd_value END),0) vol
                    FROM orders WHERE date(created_at,'localtime') >= date('now','localtime','-{days - 1} day')
                    GROUP BY d""")
    by = {r["d"]: r for r in rows}
    today = datetime.now().date()
    out = []
    for i in range(days - 1, -1, -1):
        d = (today - timedelta(days=i)).isoformat()
        r = by.get(d)
        out.append({"d": d, "label": d[5:], "n": r["n"] if r else 0, "vol": round(r["vol"]) if r else 0})
    return out


@app.get("/", response_class=HTMLResponse)
async def overview(request: Request):
    user(request)
    t = db.q1("""SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN status='completed' THEN usd_value END),0) vol
                 FROM orders WHERE created_at >= datetime('now','-1 day')""")
    y = db.q1("""SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN status='completed' THEN usd_value END),0) vol
                 FROM orders WHERE created_at >= datetime('now','-2 day') AND created_at < datetime('now','-1 day')""")
    open_orders = db.q1("SELECT COUNT(*) n FROM orders WHERE status IN ('new','accepted','in_progress')")["n"]
    new_orders = db.q1("SELECT COUNT(*) n FROM orders WHERE status='new'")["n"]
    open_tickets = db.q1("SELECT COUNT(*) n FROM tickets WHERE status='open'")["n"]
    kyc_pending = db.q1("SELECT COUNT(*) n FROM clients WHERE kyc_status='pending'")["n"]
    handle = db.q1("""SELECT AVG((julianday(e.created_at)-julianday(o.created_at))*24*60) m FROM orders o
                      JOIN order_events e ON e.order_id=o.id AND e.status='completed'
                      WHERE o.created_at >= datetime('now','-7 day')""")["m"]
    series = _daily_series(30)
    top_countries = db.q("""SELECT co.flag, co.name, COUNT(*) n, COALESCE(SUM(o.usd_value),0) vol FROM orders o
                            JOIN countries co ON co.code=o.country_code
                            WHERE o.status='completed' AND o.created_at >= datetime('now','-30 day')
                            GROUP BY co.code ORDER BY vol DESC LIMIT 8""")
    svc_mix = db.q("""SELECT service, COUNT(*) n, COALESCE(SUM(usd_value),0) vol FROM orders
                      WHERE created_at >= datetime('now','-30 day') GROUP BY service ORDER BY n DESC""")
    queue = [db.get_order(r["id"]) for r in
             db.q("SELECT id FROM orders WHERE status IN ('new','accepted','in_progress') "
                  "ORDER BY CASE status WHEN 'new' THEN 0 ELSE 1 END, created_at DESC LIMIT 10")]
    tickets = db.q("""SELECT t.*, c.username, c.full_name FROM tickets t JOIN clients c ON c.id=t.client_id
                      WHERE t.status!='closed' ORDER BY t.updated_at DESC LIMIT 6""")
    return render(request, "overview.html", t=t, y=y, open_orders=open_orders, new_orders=new_orders,
                  open_tickets=open_tickets, kyc_pending=kyc_pending, handle=handle,
                  series=series, series_json=json.dumps(series), top_countries=top_countries,
                  svc_mix=svc_mix, queue=queue, tickets=tickets)


@app.get("/api/counters")
async def counters(request: Request):
    user(request)
    last = db.q1("SELECT id, code FROM orders ORDER BY id DESC LIMIT 1")
    return JSONResponse({
        "new_orders": db.q1("SELECT COUNT(*) n FROM orders WHERE status='new'")["n"],
        "open_tickets": db.q1("SELECT COUNT(*) n FROM tickets WHERE status='open'")["n"],
        "kyc_pending": db.q1("SELECT COUNT(*) n FROM clients WHERE kyc_status='pending'")["n"],
        "loc_new": db.q1("SELECT COUNT(*) n FROM location_requests WHERE status='new'")["n"],
        "last_order_id": last["id"] if last else 0,
        "last_order_code": last["code"] if last else "",
    })


# ------------------------------------------------------------------ orders

def _order_filters(request: Request):
    p = request.query_params
    where, args = ["1=1"], []
    if p.get("status"):
        if p["status"] == "open":
            where.append("o.status IN ('new','accepted','in_progress')")
        else:
            where.append("o.status=?"); args.append(p["status"])
    if p.get("service"):
        where.append("o.service=?"); args.append(p["service"])
    if p.get("country"):
        where.append("o.country_code=?"); args.append(p["country"])
    if p.get("flag"):
        where.append("o.flags LIKE ?"); args.append(f"%{p['flag']}%")
    if p.get("q"):
        s = f"%{p['q'].strip()}%"
        where.append("(o.code LIKE ? OR c.username LIKE ? OR c.full_name LIKE ? OR ci.name LIKE ?)")
        args += [s, s, s, s]
    if p.get("days"):
        where.append(f"o.created_at >= datetime('now','-{int(p['days'])} day')")
    return " AND ".join(where), args


ORDER_SELECT = """SELECT o.*, c.username, c.full_name, c.kyc_status, ci.name city_name, co.name country_name,
                  co.flag country_flag, op.name operator_name FROM orders o
                  LEFT JOIN clients c ON c.id=o.client_id LEFT JOIN cities ci ON ci.id=o.city_id
                  LEFT JOIN countries co ON co.code=o.country_code LEFT JOIN operators op ON op.id=o.operator_id"""


@app.get("/orders", response_class=HTMLResponse)
async def orders(request: Request, page: int = 1):
    user(request)
    where, args = _order_filters(request)
    total = db.q1(f"SELECT COUNT(*) n, COALESCE(SUM(o.usd_value),0) vol FROM orders o "
                  f"LEFT JOIN clients c ON c.id=o.client_id LEFT JOIN cities ci ON ci.id=o.city_id WHERE {where}", args)
    per = 50
    rows = db.q(f"{ORDER_SELECT} WHERE {where} ORDER BY o.id DESC LIMIT {per} OFFSET {(page - 1) * per}", args)
    countries = db.q("SELECT code, name, flag FROM countries ORDER BY name")
    qs = "&".join(f"{k}={v}" for k, v in request.query_params.items() if k != "page" and v)
    return render(request, "orders.html", rows=rows, total=total, page=page, pages=max(1, -(-total["n"] // per)),
                  countries=countries, p=request.query_params, qs=qs)


@app.get("/orders.csv")
async def orders_csv(request: Request):
    user(request)
    where, args = _order_filters(request)
    rows = db.q(f"{ORDER_SELECT} WHERE {where} ORDER BY o.id DESC", args)
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = ["code", "created_at", "status", "service", "country_name", "city_name", "amount", "currency",
            "quote_rate", "final_rate", "fee_pct", "usd_value", "username", "full_name", "kyc_status",
            "operator_name", "flags"]
    w.writerow(cols)
    for r in rows:
        w.writerow([r[c] for c in cols])
    db.audit(user(request), "export.orders", "orders", "-", f"{len(rows)} rows")
    buf.seek(0)
    name = f"orders_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={name}"})


@app.get("/orders/{oid}", response_class=HTMLResponse)
async def order_detail(request: Request, oid: int):
    user(request)
    o = db.get_order(oid)
    if not o:
        raise HTTPException(404)
    events = db.q("SELECT * FROM order_events WHERE order_id=? ORDER BY id", (oid,))
    client = db.q1("SELECT * FROM clients WHERE id=?", (o["client_id"],))
    other = db.q("SELECT code, id, status, amount, currency, created_at FROM orders WHERE client_id=? AND id!=? "
                 "ORDER BY id DESC LIMIT 8", (o["client_id"], oid))
    ops = db.q("SELECT * FROM operators WHERE active=1 ORDER BY name")
    return render(request, "order_detail.html", active="orders", o=o, events=events, client=client,
                  other=other, ops=ops)


@app.post("/orders/{oid}/status")
async def order_status(request: Request, oid: int, status: str = Form(...), note: str = Form("")):
    u = user(request)
    ok, info = await bot.apply_status(oid, status, u, note.strip())
    o = db.get_order(oid)
    flash(request, info + (delivery_note(o["tg_id"] > 0 and bot.is_running()) if ok else ""), "ok" if ok else "err")
    return back(request)


@app.post("/orders/{oid}/assign")
async def order_assign(request: Request, oid: int, operator_id: int = Form(...)):
    u = user(request)
    db.assign_order(oid, operator_id, u)
    await bot.push_order_to_staff(oid)
    flash(request, "Operator assigned.")
    return back(request)


@app.post("/orders/{oid}/rate")
async def order_rate(request: Request, oid: int, rate: float = Form(...)):
    u = user(request)
    await bot.set_final_rate(oid, rate, u)
    flash(request, f"Final rate set to {rate:g}." + delivery_note(db.get_order(oid)["tg_id"] > 0 and bot.is_running()))
    return back(request)


@app.post("/orders/{oid}/message")
async def order_message(request: Request, oid: int, text: str = Form(...)):
    u = user(request)
    o = db.get_order(oid)
    sent = await bot.notify_client(o["tg_id"], f"💬 {o['code']}: {text}")
    db.ex("INSERT INTO order_events(order_id,status,actor,note,created_at) VALUES(?,?,?,?,?)",
          (oid, o["status"], u, "Message to client: " + text[:200], db.now()))
    flash(request, "Message logged." + delivery_note(sent))
    return back(request)


# ------------------------------------------------------------------ tickets

@app.get("/tickets", response_class=HTMLResponse)
async def tickets(request: Request, status: str = "active"):
    user(request)
    cond = {"active": "t.status!='closed'", "closed": "t.status='closed'", "all": "1=1"}.get(status, "1=1")
    rows = db.q(f"""SELECT t.*, c.username, c.full_name,
                    (SELECT text FROM ticket_messages m WHERE m.ticket_id=t.id ORDER BY m.id DESC LIMIT 1) last_text,
                    (SELECT COUNT(*) FROM ticket_messages m WHERE m.ticket_id=t.id) n_msgs
                    FROM tickets t JOIN clients c ON c.id=t.client_id WHERE {cond}
                    ORDER BY CASE t.status WHEN 'open' THEN 0 WHEN 'answered' THEN 1 ELSE 2 END, t.updated_at DESC""")
    return render(request, "tickets.html", rows=rows, status=status)


@app.get("/tickets/{tid}", response_class=HTMLResponse)
async def ticket_detail(request: Request, tid: int):
    user(request)
    t = db.q1("SELECT t.*, c.username, c.full_name, c.id cid, c.kyc_status FROM tickets t "
              "JOIN clients c ON c.id=t.client_id WHERE t.id=?", (tid,))
    if not t:
        raise HTTPException(404)
    msgs = db.q("SELECT * FROM ticket_messages WHERE ticket_id=? ORDER BY id", (tid,))
    orders_ = db.q("SELECT id, code, status, amount, currency FROM orders WHERE client_id=? ORDER BY id DESC LIMIT 5",
                   (t["cid"],))
    return render(request, "ticket_detail.html", active="tickets", t=t, msgs=msgs, orders=orders_)


@app.post("/tickets/{tid}/reply")
async def ticket_reply(request: Request, tid: int, text: str = Form(...)):
    u = user(request)
    sent = await bot.reply_ticket(tid, u, text.strip())
    flash(request, "Reply saved." + delivery_note(sent))
    return RedirectResponse(f"/tickets/{tid}", status_code=303)


@app.post("/tickets/{tid}/close")
async def ticket_close(request: Request, tid: int):
    u = user(request)
    await bot.close_ticket(tid, u)
    flash(request, "Ticket closed.")
    return RedirectResponse("/tickets", status_code=303)


# ------------------------------------------------------------------ clients & KYC

@app.get("/clients", response_class=HTMLResponse)
async def clients(request: Request, kyc: str = "", q: str = ""):
    user(request)
    where, args = ["1=1"], []
    if kyc:
        where.append("c.kyc_status=?"); args.append(kyc)
    if q:
        where.append("(c.username LIKE ? OR c.full_name LIKE ?)"); args += [f"%{q}%", f"%{q}%"]
    rows = db.q(f"""SELECT c.*, COUNT(o.id) n_orders,
                    COALESCE(SUM(CASE WHEN o.status='completed' THEN o.usd_value END),0) vol,
                    MAX(o.created_at) last_order FROM clients c LEFT JOIN orders o ON o.client_id=c.id
                    WHERE {' AND '.join(where)} GROUP BY c.id
                    ORDER BY CASE c.kyc_status WHEN 'pending' THEN 0 ELSE 1 END, vol DESC""", args)
    return render(request, "clients.html", rows=rows, kyc=kyc, q=q)


@app.get("/clients/{cid}", response_class=HTMLResponse)
async def client_detail(request: Request, cid: int):
    user(request)
    c = db.q1("SELECT * FROM clients WHERE id=?", (cid,))
    if not c:
        raise HTTPException(404)
    orders_ = db.q(f"{ORDER_SELECT} WHERE o.client_id=? ORDER BY o.id DESC LIMIT 50", (cid,))
    tickets_ = db.q("SELECT * FROM tickets WHERE client_id=? ORDER BY id DESC", (cid,))
    stats = db.q1("""SELECT COUNT(*) n, COALESCE(SUM(CASE WHEN status='completed' THEN usd_value END),0) vol
                     FROM orders WHERE client_id=?""", (cid,))
    today = db.client_usd_today(cid)
    logs = db.q("SELECT * FROM audit_log WHERE entity='client' AND entity_id=? ORDER BY id DESC LIMIT 20", (str(cid),))
    return render(request, "client_detail.html", active="clients", c=c, orders=orders_, tickets=tickets_,
                  stats=stats, today=today, logs=logs)


@app.post("/clients/{cid}/kyc")
async def client_kyc(request: Request, cid: int, action: str = Form(...)):
    u = user(request)
    _, info = await bot.apply_kyc(cid, action == "approve", u)
    flash(request, info)
    return back(request)


@app.post("/clients/{cid}/update")
async def client_update(request: Request, cid: int, daily_limit_usd: float = Form(...), notes: str = Form(""),
                        blocked: str = Form("")):
    u = user(request)
    db.ex("UPDATE clients SET daily_limit_usd=?, notes=?, blocked=? WHERE id=?",
          (daily_limit_usd, notes, 1 if blocked else 0, cid))
    db.audit(u, "client.update", "client", cid, f"limit={daily_limit_usd} blocked={bool(blocked)}")
    flash(request, "Client updated.")
    return back(request)


@app.get("/kyc-file/{cid}")
async def kyc_file(request: Request, cid: int):
    user(request)
    c = db.q1("SELECT kyc_file FROM clients WHERE id=?", (cid,))
    if not c or not c["kyc_file"]:
        raise HTTPException(404)
    path = (config.KYC_DIR / c["kyc_file"]).resolve()
    if config.KYC_DIR.resolve() not in path.parents or not path.exists():
        raise HTTPException(404)
    return FileResponse(path)


# ------------------------------------------------------------------ locations

@app.get("/locations", response_class=HTMLResponse)
async def locations(request: Request):
    user(request)
    countries = db.q("""SELECT co.*, COUNT(DISTINCT ci.id) n_cities,
                        (SELECT COUNT(*) FROM orders o WHERE o.country_code=co.code
                         AND o.created_at >= datetime('now','-30 day')) n_orders
                        FROM countries co LEFT JOIN cities ci ON ci.country_code=co.code
                        GROUP BY co.code ORDER BY CASE co.region WHEN 'Russia & CIS' THEN 0 WHEN 'Europe' THEN 1
                        WHEN 'Middle East' THEN 2 WHEN 'Asia' THEN 3 ELSE 4 END, co.name""")
    cities = db.q("SELECT * FROM cities ORDER BY name")
    by_country = {}
    for ci in cities:
        by_country.setdefault(ci["country_code"], []).append(ci)
    reqs = db.q("""SELECT r.*, c.username, c.full_name FROM location_requests r LEFT JOIN clients c ON c.id=r.client_id
                   ORDER BY CASE r.status WHEN 'new' THEN 0 ELSE 1 END, r.id DESC""")
    return render(request, "locations.html", countries=countries, by_country=by_country, reqs=reqs)


@app.post("/locations/country/{code}/toggle")
async def toggle_country(request: Request, code: str):
    u = user(request)
    db.ex("UPDATE countries SET active=1-active WHERE code=?", (code,))
    db.audit(u, "country.toggle", "country", code)
    return back(request)


@app.post("/locations/city/{cid}/toggle")
async def toggle_city(request: Request, cid: int):
    u = user(request)
    db.ex("UPDATE cities SET active=1-active WHERE id=?", (cid,))
    db.audit(u, "city.toggle", "city", cid)
    return back(request)


@app.post("/locations/city")
async def add_city(request: Request, country_code: str = Form(...), name: str = Form(...)):
    u = user(request)
    db.ex("INSERT INTO cities(country_code,name,active) VALUES(?,?,1)", (country_code, name.strip()))
    db.audit(u, "city.add", "city", name, country_code)
    flash(request, f"Added {name}. It's live in the bot now.")
    return back(request)


@app.post("/locations/country")
async def add_country(request: Request, code: str = Form(...), name: str = Form(...), flag: str = Form(""),
                      region: str = Form(...), currency: str = Form(...)):
    u = user(request)
    db.ex("INSERT OR IGNORE INTO countries(code,name,flag,region,currency,active) VALUES(?,?,?,?,?,1)",
          (code.upper()[:2], name.strip(), flag.strip(), region, currency.upper()))
    db.audit(u, "country.add", "country", code.upper())
    flash(request, f"Added {name}. Add at least one city so it shows in the bot.")
    return back(request)


@app.post("/locations/requests/{rid}")
async def loc_request(request: Request, rid: int, status: str = Form(...)):
    u = user(request)
    db.ex("UPDATE location_requests SET status=? WHERE id=?", (status, rid))
    db.audit(u, "location_request." + status, "location_request", rid)
    return back(request)


# ------------------------------------------------------------------ rates

@app.get("/rates", response_class=HTMLResponse)
async def rates(request: Request):
    user(request)
    rows = db.q("SELECT * FROM rates ORDER BY currency")
    return render(request, "rates.html", rows=rows)


@app.post("/rates")
async def save_rates(request: Request):
    u = user(request)
    form = await request.form()
    changed = 0
    for r in db.q("SELECT * FROM rates"):
        cur = r["currency"]
        try:
            per = float(form.get(f"per_{cur}", r["per_usdt"]))
            fee = float(form.get(f"fee_{cur}", r["fee_pct"]))
        except ValueError:
            continue
        if per != r["per_usdt"] or fee != r["fee_pct"]:
            db.ex("UPDATE rates SET per_usdt=?, fee_pct=?, updated_at=? WHERE currency=?", (per, fee, db.now(), cur))
            db.audit(u, "rate.update", "rate", cur, f"{r['per_usdt']}→{per}, fee {r['fee_pct']}→{fee}")
            changed += 1
    new_cur = (form.get("new_currency") or "").strip().upper()
    if new_cur and form.get("new_per"):
        db.ex("INSERT OR REPLACE INTO rates(currency,per_usdt,fee_pct,updated_at) VALUES(?,?,?,?)",
              (new_cur, float(form["new_per"]), float(form.get("new_fee") or 0), db.now()))
        changed += 1
    flash(request, f"{changed} rate(s) updated. The bot uses them for new quotes immediately.")
    return RedirectResponse("/rates", status_code=303)


# ------------------------------------------------------------------ team, faq, settings, audit

@app.get("/team", response_class=HTMLResponse)
async def team(request: Request):
    user(request)
    rows = db.q("""SELECT op.*, COUNT(o.id) n_total,
                   SUM(o.status IN ('accepted','in_progress')) n_active,
                   SUM(o.status='completed' AND o.updated_at >= datetime('now','-7 day')) n_week
                   FROM operators op LEFT JOIN orders o ON o.operator_id=op.id GROUP BY op.id ORDER BY op.name""")
    return render(request, "team.html", rows=rows)


@app.post("/team")
async def team_add(request: Request, name: str = Form(...), tg_username: str = Form("")):
    u = user(request)
    db.ex("INSERT INTO operators(name,tg_username,active) VALUES(?,?,1)", (name.strip(), tg_username.strip().lstrip("@")))
    db.audit(u, "operator.add", "operator", name)
    return back(request)


@app.post("/team/{opid}/toggle")
async def team_toggle(request: Request, opid: int):
    u = user(request)
    db.ex("UPDATE operators SET active=1-active WHERE id=?", (opid,))
    db.audit(u, "operator.toggle", "operator", opid)
    return back(request)


@app.get("/settings", response_class=HTMLResponse)
async def settings(request: Request):
    user(request)
    faq = db.q("SELECT * FROM faq ORDER BY sort, id")
    real_clients = db.q1("SELECT COUNT(*) n FROM clients WHERE tg_id>0")["n"]
    return render(request, "settings.html", faq=faq, real_clients=real_clients)


@app.post("/settings/faq")
async def faq_save(request: Request):
    u = user(request)
    form = await request.form()
    for r in db.q("SELECT id FROM faq"):
        qq, a = form.get(f"q_{r['id']}", "").strip(), form.get(f"a_{r['id']}", "").strip()
        if not qq:
            db.ex("DELETE FROM faq WHERE id=?", (r["id"],))
        else:
            db.ex("UPDATE faq SET question=?, answer=? WHERE id=?", (qq, a, r["id"]))
    if (form.get("new_q") or "").strip():
        db.ex("INSERT INTO faq(question,answer,sort) VALUES(?,?,99)", (form["new_q"].strip(), form.get("new_a", "").strip()))
    db.audit(u, "faq.update", "faq", "-")
    flash(request, "FAQ saved. The bot shows the new text right away.")
    return RedirectResponse("/settings", status_code=303)


@app.post("/settings/staff-chat")
async def staff_chat_save(request: Request, chat_id: str = Form("")):
    u = user(request)
    db.set_setting("staff_chat_id", chat_id.strip())
    db.audit(u, "staff.bind", "chat", chat_id)
    flash(request, "Staff group saved.")
    return RedirectResponse("/settings", status_code=303)


@app.post("/settings/broadcast")
async def broadcast(request: Request, text: str = Form(...)):
    u = user(request)
    sent = 0
    for c in db.q("SELECT tg_id FROM clients WHERE tg_id>0 AND blocked=0"):
        if await bot.notify_client(c["tg_id"], text):
            sent += 1
    db.audit(u, "broadcast", "clients", "-", f"sent to {sent}: {text[:100]}")
    flash(request, f"Broadcast sent to {sent} client(s).")
    return RedirectResponse("/settings", status_code=303)


@app.post("/settings/daily-summary")
async def daily_summary(request: Request):
    user(request)
    ok = await bot.send_staff(bot.daily_summary_text())
    flash(request, "Summary posted to the staff group." if ok else "Staff group not connected.", "ok" if ok else "err")
    return RedirectResponse("/settings", status_code=303)


@app.get("/audit", response_class=HTMLResponse)
async def audit(request: Request, q: str = ""):
    user(request)
    args = []
    where = "1=1"
    if q:
        where = "(actor LIKE ? OR action LIKE ? OR entity_id LIKE ? OR details LIKE ?)"
        args = [f"%{q}%"] * 4
    rows = db.q(f"SELECT * FROM audit_log WHERE {where} ORDER BY id DESC LIMIT 300", args)
    return render(request, "audit.html", rows=rows, q=q)


# ------------------------------------------------------------------ demo helper

@app.post("/demo/simulate-order")
async def simulate_order(request: Request):
    """Creates a realistic incoming order from a sample client, for demos without a phone at hand."""
    u = user(request)
    rnd = random.Random()
    c = db.q1("SELECT * FROM clients WHERE tg_id<0 ORDER BY RANDOM() LIMIT 1")
    city = db.q1("""SELECT ci.id, ci.country_code, co.currency FROM cities ci JOIN countries co ON co.code=ci.country_code
                    WHERE ci.active=1 AND co.active=1 ORDER BY RANDOM() LIMIT 1""")
    svc = rnd.choice(list(db.SERVICES))
    cur = rnd.choice([city["currency"], "USD", "EUR", "USDT"])
    per = db.quote(cur, 1)[0] or 1
    amount = round(rnd.choice([300, 500, 800, 1200, 2000, 3500]) * per, -1 if per > 10 else 0)
    o = db.create_order(c, svc, city["country_code"], city["id"], amount, cur, actor=db.client_label(c))
    await bot.push_order_to_staff(o["id"])
    db.audit(u, "demo.simulate", "order", o["code"])
    flash(request, f"Simulated incoming order {o['code']}.")
    return back(request)
