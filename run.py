"""Start the web app + API + Telegram bot together:  python run.py"""
import logging

import uvicorn

from server import config

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    print(f"\n  БЛАГООБМЕН demo: http://{config.HOST}:{config.PORT}\n")
    uvicorn.run("server.main:app", host=config.HOST, port=config.PORT, log_level="info")
