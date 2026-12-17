"""Chay MISA Download Tool (web) + bot Telegram trong cung mot tien trinh.

Ban .exe: tien trinh goc chi giam sat (khoi dong lai tien trinh con khi bot dung hoac yeu cau
khoi dong lai bang ma thoat 3), tien trinh con (--child) moi chay that.
"""
import paths  # phai dung dau tien: ban .exe dung no de uu tien ban yt-dlp moi tai ve
import logging
import os
import subprocess
import sys
import threading
import time

RESTART_CODE = 3


def supervise():
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    while True:
        code = subprocess.call([sys.executable, "--child"], creationflags=flags)
        if code != RESTART_CODE:
            time.sleep(15)


def setup_logging():
    kw = {"format": "%(asctime)s %(levelname)s %(message)s", "level": logging.INFO}
    if paths.FROZEN:  # khong co console: ghi log ra file
        log = paths.DATA / "logs" / "bot.log"
        try:
            if log.exists() and log.stat().st_size > 5_000_000:
                os.replace(log, log.with_suffix(".log.old"))
        except OSError:
            pass
        sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)
        kw["stream"] = sys.stdout
    logging.basicConfig(**kw)


def auto_update():
    """Ban .exe: sau khi khoi dong 1 phut, kiem tra yt-dlp moi; co thi khoi dong lai de dung."""
    time.sleep(60)
    try:
        import updater
        changed, text = updater.update()
        logging.info("Cap nhat yt-dlp: %s", text)
        if changed:
            os._exit(RESTART_CODE)
    except Exception as e:
        logging.warning("Khong cap nhat duoc yt-dlp: %s", e)


def main():
    setup_logging()
    import bot
    import webapp
    threading.Thread(target=webapp.serve, daemon=True, name="web").start()
    if paths.FROZEN:
        threading.Thread(target=auto_update, daemon=True, name="update").start()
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
    if paths.FROZEN and "--child" not in sys.argv:
        supervise()
    else:
        main()
