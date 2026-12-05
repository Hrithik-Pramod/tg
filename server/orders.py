"""Order state changes done on the server (bot buttons, background processing).
Mirrors `actions` in src/store.js."""
import random
import secrets
import time

from . import db
from .rates import CURRENCIES

CRYPTO = {"USDTTRC20", "BTC", "GRAM"}


def _now_ms() -> int:
    return int(time.time() * 1000)


def _txid(code: str) -> str:
    return secrets.token_hex(32) if code in CRYPTO else "DEMO-" + secrets.token_hex(4).upper()


def _with_status(o: dict, patch: dict) -> dict:
    new = {**o, **patch}
    if patch.get("status") and patch["status"] != o.get("status"):
        new["history"] = [*(o.get("history") or []), {"status": patch["status"], "at": _now_ms()}]
    return new


def apply(order_id: str, action: str) -> tuple[dict | None, dict | None]:
    o = db.get_order(order_id)
    if not o:
        return None, None
    s = o.get("status")
    now = _now_ms()
    patch = None
    if action == "paid" and s in ("awaiting_payment", "checking") and not o.get("paymentReceivedAt"):
        patch = {"status": "checking", "paymentReceivedAt": now,
                 "aml": o.get("aml") or {"score": random.randint(2, 7), "level": "low"}}
    elif action == "approve" and s in ("awaiting_payment", "checking"):
        aml = o.get("aml") if o.get("aml") and o["aml"].get("level") != "high" else {"score": 4, "level": "low"}
        patch = {"status": "payout_sent", "payoutAt": now, "paymentReceivedAt": o.get("paymentReceivedAt") or now,
                 "aml": aml, "txid": _txid(o["to"])}
    elif action == "flag" and s in ("awaiting_payment", "checking"):
        patch = {"status": "flagged", "aml": {"score": 78, "level": "high"}, "flaggedAt": now, "prevStatus": s}
    elif action == "unflag" and s == "flagged":
        patch = {"status": "checking" if (o.get("paymentReceivedAt") or o.get("paidClaimedAt")) else "awaiting_payment",
                 "aml": {"score": 6, "level": "low", "reviewed": True}}
    elif action == "complete" and s == "payout_sent":
        patch = {"status": "completed", "completedAt": now}
    elif action == "cancel" and s in ("awaiting_payment", "flagged"):
        patch = {"status": "cancelled"}
    if patch is None:
        return o, None
    return db.save_order(_with_status(o, patch))


def tick(settings: dict) -> list[tuple[dict, dict]]:
    """Background processing: payouts confirm after 5 s; optional autopilot."""
    changed = []
    now = _now_ms()
    for o in db.list_orders():
        s = o.get("status")
        action = None
        if s == "payout_sent" and now - (o.get("payoutAt") or now) > 5000:
            action = "complete"
        elif settings.get("autopilot") and s == "checking":
            if not o.get("paymentReceivedAt") and o.get("paidClaimedAt") and now - o["paidClaimedAt"] > 3000:
                action = "paid"
            elif o.get("paymentReceivedAt") and (o.get("aml") or {}).get("level") != "high" and now - o["paymentReceivedAt"] > 4500:
                action = "approve"
        if action:
            prev, cur = apply(o["id"], action)
            if cur:
                changed.append((prev, cur))
    return changed


def amount(o: dict, side: str) -> str:
    code = o["from"] if side == "from" else o["to"]
    c = CURRENCIES[code]
    v = o["amountFrom"] if side == "from" else o["amountTo"]
    return f"{v:,.{min(c['dp'], 6)}f}".replace(",", " ") + " " + c["unit"]
