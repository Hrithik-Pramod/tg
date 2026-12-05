"""Settings from environment / .env"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
# Public HTTPS address of this app, e.g. https://blago-demo.example.com
# Telegram only opens Mini Apps over HTTPS. With http:// the bot sends a normal link instead.
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip().rstrip("/")
STAFF_CHAT_ID = os.getenv("STAFF_CHAT_ID", "").strip()
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "3000"))
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))
WEB_DIR = Path(os.getenv("WEB_DIR", ROOT / "dist"))

DATA_DIR.mkdir(parents=True, exist_ok=True)


def webapp_is_https() -> bool:
    return WEBAPP_URL.startswith("https://")
