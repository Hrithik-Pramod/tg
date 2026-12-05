"""Mock rates, same formula as src/data.js (DEMO data, not real prices)."""
import math
import time

CURRENCIES = {
    "USDTTRC20": {"unit": "USDT", "usd": 1, "vol": 0.0003, "dp": 2, "seed": 1.1, "ru": "Tether USDT (TRC-20)", "en": "Tether USDT (TRC-20)"},
    "BTC": {"unit": "BTC", "usd": 97250, "vol": 0.004, "dp": 6, "seed": 2.7, "ru": "Bitcoin", "en": "Bitcoin"},
    "GRAM": {"unit": "TON", "usd": 5.42, "vol": 0.006, "dp": 2, "seed": 4.3, "ru": "Toncoin", "en": "Toncoin"},
    "SBERRUB": {"unit": "RUB", "usd": 1 / 97.8, "vol": 0.0012, "dp": 0, "seed": 0.6, "ru": "Сбербанк", "en": "Sberbank"},
    "TCSBRUB": {"unit": "RUB", "usd": 1 / 97.8, "vol": 0.0012, "dp": 0, "seed": 0.6, "ru": "Т-Банк", "en": "T-Bank"},
    "SBPRUB": {"unit": "RUB", "usd": 1 / 97.8, "vol": 0.0012, "dp": 0, "seed": 0.6, "ru": "СБП", "en": "SBP"},
    "CASHUSD": {"unit": "USD", "usd": 1, "vol": 0, "dp": 2, "seed": 0, "ru": "Наличные USD", "en": "Cash USD"},
}

DEFAULT_MARKUP = 1.5


def price_usd(code: str, now_ms: float | None = None) -> float:
    c = CURRENCIES[code]
    t = math.floor((now_ms if now_ms is not None else time.time() * 1000) / 3000)
    wobble = math.sin(t * 0.9 + c["seed"] * 3) * 0.6 + math.sin(t * 0.37 + c["seed"]) * 0.4
    return c["usd"] * (1 + c["vol"] * wobble)


def rate(frm: str, to: str, markup: float = DEFAULT_MARKUP) -> float:
    return price_usd(frm) / price_usd(to) * (1 - markup / 100)


def fmt_num(n: float, dp: int) -> str:
    s = f"{n:,.{dp}f}".replace(",", " ")
    return s


def fmt_rate(frm: str, to: str, r: float) -> str:
    a, b = CURRENCIES[frm], CURRENCIES[to]
    if r >= 1:
        return f"1 {a['unit']} = {fmt_num(r, 2 if r > 1000 else 4)} {b['unit']}"
    inv = 1 / r
    return f"{fmt_num(inv, 2 if inv > 1000 else 4)} {a['unit']} = 1 {b['unit']}"
