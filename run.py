"""Start the admin dashboard and the Telegram bot together:  python run.py"""
import logging

import uvicorn

from app import config

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    print(f"\n  Admin dashboard: http://{config.HOST}:{config.PORT}  (login {config.ADMIN_USERNAME} / see .env)\n")
    uvicorn.run("app.web:app", host=config.HOST, port=config.PORT, log_level="info")
