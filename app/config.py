"""Settings, read from environment variables or a .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _list(name: str) -> list[str]:
    raw = os.getenv(name, "")
    return [x.strip().upper() for x in raw.split(",") if x.strip()]


BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
# Optional: the staff group id. You can also bind it from Telegram with /bindstaff.
STAFF_CHAT_ID = os.getenv("STAFF_CHAT_ID", "").strip()

BRAND_NAME = os.getenv("BRAND_NAME", "CashDesk")

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admin123")
SECRET_KEY = os.getenv("SECRET_KEY", "change-me-demo-secret")

HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8000"))

# Compliance settings (placeholders for the demo, the business must set real values)
KYC_THRESHOLD_USD = float(os.getenv("KYC_THRESHOLD_USD", "1000"))
DEFAULT_DAILY_LIMIT_USD = float(os.getenv("DEFAULT_DAILY_LIMIT_USD", "10000"))
# Countries where orders are refused outright (ISO codes, e.g. "KP,IR")
BLOCKED_COUNTRIES = _list("BLOCKED_COUNTRIES")
# Countries where every order is flagged for manual compliance review
REVIEW_COUNTRIES = _list("REVIEW_COUNTRIES")

DB_PATH = Path(os.getenv("DB_PATH", str(BASE_DIR / "data" / "cashdesk.db")))
KYC_DIR = BASE_DIR / "data" / "kyc"
KYC_DIR.mkdir(parents=True, exist_ok=True)

# Public https address of this app, used for the Telegram Mini App (e.g. https://cashdesk.example.com).
# Telegram only opens Mini Apps over https. Leave empty to hide the "Order in app" button.
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip().rstrip("/")

# Live rates: fetch market FX rates (USDT treated as 1 USD) and apply each currency's markup.
LIVE_RATES = os.getenv("LIVE_RATES", "1") == "1"
RATES_REFRESH_MIN = int(os.getenv("RATES_REFRESH_MIN", "15"))
RATES_API_URL = os.getenv("RATES_API_URL", "https://open.er-api.com/v6/latest/USD")

# Alerts
STALE_MINUTES = int(os.getenv("STALE_MINUTES", "10"))          # ping staff if a new order waits this long
MEETING_REMINDER_MIN = int(os.getenv("MEETING_REMINDER_MIN", "30"))
TIMEZONE = os.getenv("TIMEZONE", "UTC")                         # for meeting times, e.g. Europe/Moscow

REFERRAL_BONUS_TEXT = os.getenv("REFERRAL_BONUS_TEXT",
                                "For every friend who completes an order you get a 0.5% fee discount.")
