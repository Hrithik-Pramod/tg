# БЛАГООБМЕН (blago.cx) — exchanger demo

Interactive pitch demo: website, Telegram Mini App and 24/7 operator panel in one React app.
**Demo only**: rates are mock, deposit addresses and card numbers are obvious placeholders, nothing takes real payments.

Stack: React 18 + Vite 6 + Tailwind CSS 3 + Lucide icons. No backend — all state lives in `localStorage`
and syncs instantly between views, browser tabs and windows (storage event + BroadcastChannel).

## Run locally

```bash
npm install
npm run dev        # http://localhost:5173
npm run build      # production build -> dist/
npm run preview    # serve dist/ on http://localhost:4173
```

`dist/` is plain static files: open it from any static host (it uses relative paths, so a subfolder works too).

## Deploy with Docker (Linux server)

```bash
# from the project folder
docker compose up -d --build        # serves on http://<server-ip>:8080
docker compose logs -f              # logs
docker compose down                 # stop
```

Without compose:

```bash
docker build -t blago-demo .
docker run -d --name blago-demo --restart unless-stopped -p 8080:80 blago-demo
```

Change the port in `docker-compose.yml` (`"8080:80"`). The nginx config sends `noindex` so the demo is not indexed.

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
