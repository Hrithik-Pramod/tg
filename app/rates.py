"""Live market rates. USDT is treated as 1 USD (a stablecoin); the client rate is the market rate minus
the per-currency markup (our spread). Only currencies set to mode 'live' in the dashboard are updated."""
import logging

import httpx

from . import config, db

log = logging.getLogger("cashdesk.rates")


async def fetch_market() -> dict[str, float]:
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(config.RATES_API_URL)
        r.raise_for_status()
        data = r.json()
    rates = data.get("rates") or data.get("conversion_rates") or {}
    return {k.upper(): float(v) for k, v in rates.items()}


def client_rate(market: float, markup_pct: float) -> float:
    """Units of currency the client gets per 1 USDT, after our markup."""
    return round(market * (1 - (markup_pct or 0) / 100), 6)


async def refresh(actor: str = "system") -> tuple[int, str]:
    """Returns (number of currencies updated, status text). Never raises."""
    try:
        market = await fetch_market()
    except Exception as ex:  # network down, API changed...
        msg = f"failed: {ex.__class__.__name__}"
        db.set_setting("rates_last_status", msg)
        log.warning("live rates %s", msg)
        return 0, msg
    n = 0
    for r in db.q("SELECT * FROM rates"):
        m = market.get(r["currency"])
        if r["currency"] == "USDT":
            m = 1.0
        if not m:
            continue
        db.ex("UPDATE rates SET market=? WHERE currency=?", (m, r["currency"]))
        if r["mode"] == "live":
            db.ex("UPDATE rates SET per_usdt=?, updated_at=? WHERE currency=?",
                  (client_rate(m, r["markup_pct"]), db.now(), r["currency"]))
            n += 1
    msg = f"ok · {len(market)} market rates · {n} live currencies updated"
    db.set_setting("rates_last_status", msg)
    db.set_setting("rates_last_fetch", db.now())
    if n:
        db.audit(actor, "rates.live_refresh", "rates", "-", msg)
    return n, msg
