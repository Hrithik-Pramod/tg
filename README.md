# CashDesk: Telegram support & operations bot + owner dashboard (demo)

A working demo for a cash withdrawal / cash ⇄ USDT exchange / bill payment / bank transfer service
operating in 60+ countries. One Python process runs both:

- **The Telegram bot** that clients use (orders, support chat, locations, rates, FAQ, ID upload), plus a
  **staff panel inside a private Telegram group** (Accept / Assign / Reject buttons, reply-to-answer).
- **A web admin dashboard** where the owner sees and manages everything: orders, statuses, support tickets,
  clients and KYC, locations, rates and fees, operators, daily stats, audit log, CSV export.

Everything a staff member does in Telegram shows up in the dashboard, and everything done in the dashboard
is pushed to Telegram (the client gets a message, the staff group card updates).

> **Demo data:** the database is pre-filled with ~70 fake clients and ~30 days of fake orders so the dashboard
> looks alive. **All rates are mock numbers**, clearly labelled as indicative. Sample clients can't receive
> Telegram messages; real people who press /start can.

---

## 1. Setup (about 5 minutes)

Requirements: **Python 3.10+** (3.11 to 3.13 recommended).

### Quick start
- **Windows:** double-click `start.bat`
- **macOS / Linux:** `./start.sh`

These create a virtual environment, install the requirements, copy `.env.example` to `.env`, and start the app.
Open **http://127.0.0.1:8000** and sign in with `admin` / `admin123`.

Without a bot token the dashboard runs alone in **demo mode** on sample data. That's enough to show the panel.

### Manual start
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate     macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
python run.py
```

### Deploy on a server with Docker
```bash
git clone https://github.com/Hrithik-Pramod/tg.git cashdesk && cd cashdesk
cp .env.example .env
nano .env        # paste BOT_TOKEN, set ADMIN_PASSWORD and a long random SECRET_KEY
docker compose up -d --build
docker compose logs -f     # look for "Bot @your_bot is running"
```
- The dashboard is on port **8000** (change with `DASHBOARD_PORT=8080` in `.env`). Open `http://SERVER_IP:8000`.
  For anything beyond a quick demo, put it behind HTTPS (Caddy or Nginx) or restrict the port with a firewall.
- The bot uses long polling, so no domain, webhook or open inbound port is needed for Telegram.
- The SQLite database and KYC uploads live in the `cashdesk-data` Docker volume and survive restarts/rebuilds.
- Update: `git pull && docker compose up -d --build`. Reset sample data:
  `docker compose exec cashdesk python -m app.seed --reset && docker compose restart`.
- Run only **one** copy of the bot per token. Two instances polling the same token conflict.

## 2. Connect Telegram

### a) Create the bot with BotFather
1. In Telegram, open **@BotFather** and send `/newbot`.
2. Pick a display name (e.g. *CashDesk Demo*) and a username ending in `bot` (e.g. `cashdesk_demo_bot`).
3. BotFather replies with a token like `7712345678:AAH...`. Paste it into `.env`:
   ```
   BOT_TOKEN=7712345678:AAH...
   ```
4. Optional polish in BotFather: `/setdescription`, `/setuserpic`, and `/setcommands` with:
   ```
   start - Main menu
   cancel - Cancel the current step
   ```
5. Restart `python run.py`. The sidebar of the dashboard should show **Bot @your_bot** with a green dot.

### b) Create the staff group
1. Create a Telegram group, e.g. *CashDesk Staff*, and add your bot to it.
2. In the group, send **`/bindstaff`**. The bot answers "This group is now the staff panel".
3. Done. New orders, tickets, ID uploads and location requests now appear in that group.

Staff in the group can:
- tap **Accept / Assign / Reject**, then **In progress / Complete / Cancel** on each order card,
- **reply** (Telegram "Reply") to any order or ticket message to write to the client through the bot,
- `/rate ORD-1001 92.5` to fix the final rate, `/order ORD-1001` to pull up an order, `/stats` for the last 24h.

The bot only needs its default privacy mode: it sees commands and replies to its own messages, nothing else.

## 3. Demo script (10 minutes)

Have the dashboard open on a laptop/projector, the bot on your phone, and the staff group on a second
phone or Telegram Desktop.

1. **The problem (30s).** "Today orders arrive as private messages to your personal account, across 60+
   countries. Nothing is tracked, staff can't share the load, and you can't see the numbers."
2. **Client side (2 min).** On the phone, open the bot, press **Start**. Tap **💱 New order** → *Cash
   withdrawal* → *Middle East* → *UAE* → *Dubai* → *AED* → type `4000`. Show the indicative quote and the
   confirmation, then confirm. The client gets ticket **ORD-xxxx** instantly.
3. **Staff side (2 min).** The order card pops into the staff group. Tap **👤 Assign** → pick an operator,
   then **✅ Accept**. The client's phone buzzes: "accepted by Maria". Reply to the card with
   "Courier will be at the hotel lobby at 15:00" → the client receives it from the bot, not from a personal
   account. Type `/rate ORD-xxxx 3.66` → the client gets the fixed rate. Tap **Complete**.
4. **Owner dashboard (3 min).** On the laptop, the toast "New order ORD-xxxx" appeared. Walk through:
   - **Overview**: orders and volume per day, top countries, service mix, live queue with one-click actions.
   - **Orders**: filter by country/service/status, open the order you just made and show its **timeline**
     (every step, who did it, when). Click **Export CSV** to open it in Excel.
   - **Locations**: pause a city or add "Malaga" → it appears in the bot immediately. Show the
     **client requests** list ("Bali, Ubud please").
   - **Rates & fees**: change a rate → new quotes in the bot use it right away.
5. **Support (1 min).** On the phone, just type "Hi, do you work in Batumi?". It appears in the staff group
   and in **Support** in the dashboard. Answer from the dashboard → it lands on the phone.
6. **Compliance (1.5 min).** Create an order of `15000 USD`. The bot asks for ID verification and the
   staff card shows **🪪 KYC required**; **Accept is blocked** until the ID is approved. Tap **🪪 Verify ID**
   on the phone and send a photo; approve it in **Clients & KYC** (the image is shown there). Show the
   **Audit log**: every action by clients, staff and admins is recorded.
7. **Close.** "This is a demo built in days. The full version can add your real rate feed, payments,
   multiple languages (RU/EN), roles for each desk, and hosting on a server so it runs 24/7."

No phone at hand? Use **⚡ Simulate incoming order** on the Overview page.

## 4. What's in the box

| Feature | Telegram (client) | Telegram (staff group) | Dashboard |
|---|---|---|---|
| Order intake: service → region → country → city → currency → amount, ticket number | ✅ | card with buttons | Orders, live queue |
| Statuses: new → accepted → in progress → completed / rejected / cancelled, client notified each step | gets updates | buttons | buttons + note |
| Assign operator | | ✅ | ✅ + operator workload |
| Indicative quote (mock table) + final rate fixed by operator | ✅ | `/rate` | Rates & fees, per-order rate |
| Support tickets: client writes, staff reply, close | ✅ | reply-to-answer | inbox + chat view |
| Locations list + "request a new location" | ✅ | notified | manage countries/cities, requests |
| KYC: ID upload, approve/reject, orders over threshold blocked until verified | ✅ | approve/reject | view ID, approve, limits, block |
| Daily limit per client, flagged when exceeded | | flag | edit per client |
| FAQ | ✅ | | edit text |
| Broadcast to all clients | | | ✅ |
| Daily summary | | `/stats` | Overview KPIs + "post summary" |
| CSV export | | | ✅ (filters apply) |
| Audit log of every action | | | ✅ |

## 5. Configuration (`.env`)

| Key | Meaning |
|---|---|
| `BOT_TOKEN` | From @BotFather. Empty = dashboard-only demo mode. |
| `STAFF_CHAT_ID` | Optional; `/bindstaff` in the group sets it for you. |
| `BRAND_NAME` | Name shown in the bot and dashboard. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `SECRET_KEY` | Dashboard login. **Change before showing it to anyone.** |
| `KYC_THRESHOLD_USD` | Orders at or above this need a verified ID (default 1000, placeholder). |
| `DEFAULT_DAILY_LIMIT_USD` | Per-client daily limit before an order is flagged (default 10000, placeholder). |
| `BLOCKED_COUNTRIES` | ISO codes hidden from the bot, e.g. `KP,IR`. |
| `REVIEW_COUNTRIES` | ISO codes where every order is flagged for manual compliance review. |

Reset the sample data: stop the app, then `python -m app.seed --reset`.

Run the offline bot test (fakes Telegram, drives a full order + support + KYC flow):
`python -m tests.test_bot_offline`

## 6. Project layout

```
run.py                 starts dashboard + bot together (uvicorn)
app/config.py          settings from .env
app/db.py              SQLite schema and data helpers (orders, tickets, clients, audit...)
app/bot.py             Telegram bot: client menu, order wizard, staff group panel, support relay, KYC
app/web.py             FastAPI dashboard routes
app/seed.py            countries/cities, mock rates, sample clients/orders/tickets
app/templates/         dashboard pages (Jinja2)
app/static/            CSS + small JS (chart tooltips, live counters)
data/                  cashdesk.db (SQLite) and kyc/ uploads, created at first run
tests/                 offline end-to-end bot test
```

Stack: python-telegram-bot 22 (async, long polling), FastAPI + Jinja2 (server-rendered, no build step),
SQLite. No external services besides Telegram.

## 7. Notes for a production version (not in the demo)

- **Hosting:** a small VPS with HTTPS in front of the dashboard (e.g. Caddy/Nginx), webhook instead of polling,
  PostgreSQL instead of SQLite, daily backups.
- **Security:** per-staff dashboard accounts and roles, 2FA, KYC files encrypted at rest with a retention
  policy, only staff-group admins allowed to press buttons.
- **Compliance:** cash and crypto exchange businesses usually need a licence and an AML/KYC programme in each
  jurisdiction, and some countries on the list are under international sanctions. The thresholds, limits
  and country lists here are placeholders; the real rules have to come from the business and its legal advisers.
- **Rates:** connect a live USDT price source (exchange API) and add the margin per city.
- **Languages:** Russian/English (and more) for the client side.
