# БЛАГООБМЕН (blago.cx) — exchanger demo

Interactive pitch demo: website, Telegram Mini App and 24/7 operator panel in one React app.
**Demo only**: rates are mock, deposit addresses and card numbers are obvious placeholders, nothing takes real payments.

Stack: React 18 + Vite 6 + Tailwind CSS 3 + Lucide icons for the app; Python (FastAPI + python-telegram-bot 22 + SQLite)
for a small API and the Telegram bot. One Docker container runs everything.

- **Served by the Python server** (Docker): orders and settings live in SQLite, so the website, the real Telegram
  Mini App, the bot and the operator panel all see the same orders, on any device.
- **Opened as static files** (`npm run preview`, any static host): it still works, with orders kept in the
  browser's `localStorage` and synced between tabs/windows. Good for a pitch with no server.

## Deploy on the Linux server (Docker)

```bash
git clone -b claude/project-thread-w9kdwh --single-branch https://github.com/Hrithik-Pramod/tg.git blago-demo
cd blago-demo
cp .env.example .env
nano .env                       # BOT_TOKEN, WEBAPP_URL, WEB_PORT (see below)
docker compose up -d --build    # http://<server-ip>:<WEB_PORT>
docker compose logs -f          # should say "Telegram bot @... is running"
```

Update later: `git pull && docker compose up -d --build`. Stop: `docker compose down`.
Orders survive restarts in the `blago-data` volume.

`.env`:

| key | what |
| --- | --- |
| `BOT_TOKEN` | Token of a **new** bot from @BotFather (`/newbot`). Don't reuse the CashDesk token: Telegram lets only one app poll a token at a time. Empty = web app without bot. |
| `WEBAPP_URL` | Public **https** address of this app, e.g. `https://blago.yourdomain.com`. Telegram opens Mini Apps only over HTTPS. With `http://` the bot sends a normal link that opens the browser instead. |
| `WEB_PORT` | Host port (default `3000`; CashDesk uses `8000`). |
| `STAFF_CHAT_ID` | Optional. Easier: add the bot to the operators' group and send `/bindstaff` there. |

HTTPS: put the port behind the reverse proxy you already use (nginx / Caddy / Traefik) with a certificate,
or run a quick Cloudflare tunnel: `cloudflared tunnel --url http://localhost:3000` and put the printed
`https://….trycloudflare.com` address into `WEBAPP_URL`, then `docker compose up -d`.

## Telegram bot

- `/start` — greeting (RU/EN from the user's Telegram language) with **Open exchanger** (opens the Mini App),
  **Rates**, **My orders** and a link to the website. The chat's menu button also opens the Mini App.
- `/rates` — demo rates for the main pairs (same formula and operator markup as the app).
- `/myorders` — the user's orders created in the Mini App.
- `/bindstaff` in a group — makes it the operator group. Each new order is posted there as a card with
  **Payment received / Approve & payout / Flag AML / Clear flag / Cancel** buttons. Pressing them changes the
  order everywhere: the client's screen updates live and the card is edited in place. Status changes made in the
  web operator panel update the same card.
- The client gets a DM for each status change (only for orders made in the Mini App with valid Telegram `initData`).
- Inside Telegram the app runs full screen, greets the real user, pre-fills `@username`, and uses Telegram's
  native MainButton. `initData` is verified on the server with the bot token (HMAC-SHA256).

## Run locally without Docker

```bash
npm install && npm run build
python -m venv .venv && . .venv/bin/activate && pip install -r server/requirements.txt
cp .env.example .env            # BOT_TOKEN optional
python run.py                   # http://127.0.0.1:3000
python -m tests.test_offline    # offline checks for API, initData and bot logic
```

Frontend only: `npm run dev` (http://localhost:5173; proxies `/api` to `python run.py` if it is running).

## Running the pitch

The dark bar at the top switches between the three views:

1. **Веб-сайт / Web View** — full site with calculator, reserves and volume discounts.
2. **Telegram Mini App** — phone frame with a Telegram header, `initData` greeting and a bottom MainButton.
3. **Панель оператора / Operator Panel** — live queue, approve / flag AML, markup slider, reserves, BestChange XML.

Suggested script:

1. Web View: type 6000 USDT → watch the VIP badge and progress bar. *Continue* → *Fill with demo data* → *Create order*.
2. Show the 20:00 lock timer, QR and copy buttons. Click *Simulate incoming payment* (AML badge appears).
3. Operator Panel (or the "Operator panel" link at the top, which opens it in a second window side-by-side):
   the order is in the queue with a toast. Click *Approve & Send Payout* → the customer view moves to *Payout sent*,
   then *Completed / Улыбаетесь* with receipt, referral link and review form. The review shows up in the operator queue.
4. Telegram Mini App: same flow on a phone frame; then in the panel click *Flag AML* to show the compliance state.
5. Move the markup slider → calculator rates change instantly. Open *View Live BestChange XML*.
6. *Autopilot* in the panel auto-approves low-risk orders if you present alone.
7. *Reset demo* (click twice) clears all orders between rehearsals. RU / EN switch is in the top bar and the site header.

## Where things are

- `src/data.js` — currencies, mock prices, reserves, tiers, limits, placeholder deposit details
- `src/store.js` — localStorage store and order actions
- `src/i18n.js` — RU / EN strings
- `src/components/ExchangeFlow.jsx` — calculator → requisites → payment → tracking → completion
- `src/components/Operator.jsx` — operator panel and BestChange XML export
- `src/App.jsx` — demo switcher, website layout, Telegram frame
- `server/main.py` — FastAPI: `/api/*` + serves `dist/`; runs the bot in the same process
- `server/bot.py` — Telegram bot; `server/orders.py` — server-side order actions; `server/tgauth.py` — initData check
