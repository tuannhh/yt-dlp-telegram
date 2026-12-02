"""Chay Xuong Download (web) + bot Telegram trong cung mot tien trinh."""
import logging
import threading
import time

import bot
import webapp

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)


def main():
    threading.Thread(target=webapp.serve, daemon=True, name="web").start()
    while True:  # bot loi (mat mang luc khoi dong...) khong lam sap trang web
        try:
            bot.main()
        except SystemExit as e:  # thieu token -> chi chay web
            logging.warning("Bot khong chay: %s", e)
            while True:
                time.sleep(3600)
        except Exception:
            logging.exception("Bot dung, thu lai sau 15 giay")
        time.sleep(15)


if __name__ == "__main__":
    main()
