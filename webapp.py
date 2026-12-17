"""MISA Download Tool - trang web cuc bo (http://localhost:4800) de tai video/audio bang yt-dlp."""
import json
import logging
import mimetypes
import os
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

import bot
import drive_upload
import updater
from paths import DATA, FROZEN, RES, read_env, set_env

log = logging.getLogger("web")
PORT = int(os.getenv("WEB_PORT", "4800"))
OUT = bot.DOWNLOAD_DIR / "Xuong download"
HISTORY = DATA / "data" / "history.json"
HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}", f"[::1]:{PORT}"}

JOBS: dict[str, dict] = {}
LOCK = threading.Lock()
POOL = ThreadPoolExecutor(max_workers=2)
MODES = {"best", "1080", "720", "mp3", "audio"}


def ytdlp_version():
    try:
        import yt_dlp.version
        return yt_dlp.version.__version__
    except Exception:
        return ""


def tg_getme(token: str) -> str:
    """Kiem tra token bang getMe, tra ve username bot."""
    import urllib.error
    import urllib.request
    if not re.fullmatch(r"\d{6,}:[\w-]{30,}", token):
        raise ValueError("Token khong dung dinh dang (dang 123456789:AA...)")
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getMe", timeout=20) as r:
            return json.load(r)["result"]["username"]
    except urllib.error.HTTPError as e:
        raise ValueError("Telegram tu choi token nay (sai hoac da bi thu hoi)") from e
    except OSError as e:
        raise ValueError("Khong ket noi duoc Telegram, kiem tra mang") from e


def restart_soon():
    threading.Timer(1.0, lambda: os._exit(3)).start()  # launcher tu chay lai


def save_history():
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    with LOCK:
        data = list(JOBS.values())
    HISTORY.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def load_history():
    if not HISTORY.exists():
        return
    try:
        for j in json.loads(HISTORY.read_text(encoding="utf-8")):
            if j["status"] in ("queued", "expanding", "downloading", "processing", "uploading"):
                j["status"], j["error"] = "error", "Bi ngat do tat/khoi dong lai may"
            JOBS[j["id"]] = j
    except Exception:
        log.exception("Khong doc duoc lich su")


def set_job(j, **kw):
    with LOCK:
        j.update(kw)


def run_job(j):
    outdir = OUT / j["id"]
    try:
        set_job(j, status="downloading", percent=0)

        def hook(d):
            info = d.get("info_dict") or {}
            if info.get("title") and not j.get("title"):
                set_job(j, title=info["title"])
            if d["status"] == "downloading":
                tot = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                pct = d["downloaded_bytes"] * 100 / tot if tot else 0
                set_job(j, percent=round(pct, 1), speed=d.get("_speed_str", "").strip(),
                        eta=d.get("_eta_str", "").strip())

        def pp(d):
            if d["status"] == "started":
                set_job(j, status="processing", percent=100, speed="", eta="")

        path = bot.do_download(j["url"], j["mode"], outdir, hook, pp, j.get("prefix", ""))
        set_job(j, status="done", percent=100, file=path.name, size=path.stat().st_size,
                speed="", eta="", finished=time.time())
        save_history()
        if j.get("drive"):
            do_upload(j)
    except Exception as e:
        log.exception("Loi tai %s", j["url"])
        set_job(j, status="error", error=str(e)[-400:])
    save_history()


def new_job(url, mode, drive, **extra):
    j = {"id": uuid.uuid4().hex[:8], "url": url, "mode": mode, "title": "",
         "status": "queued", "percent": 0, "speed": "", "eta": "", "file": "",
         "size": 0, "error": "", "drive": bool(drive) and drive_upload.is_configured(),
         "drive_link": "", "created": time.time(), **extra}
    with LOCK:
        JOBS[j["id"]] = j
    return j


def expand_job(ph, whole):
    """Doc playlist roi tach thanh tung video (moi video mot tac vu rieng)."""
    try:
        set_job(ph, status="expanding", title="Dang doc playlist ...")
        url = bot.playlist_page_url(ph["url"]) if whole else ph["url"]
        info = bot.fetch_info(url)
        items = bot.playlist_items(info)[:bot.MAX_PLAYLIST]
        if not items:
            raise RuntimeError("Playlist trong hoac khong doc duoc video nao")
        name = info.get("title") or "Playlist"
        width = max(2, len(str(len(items))))
        for i, (u, t) in enumerate(items, 1):
            j = new_job(u, ph["mode"], ph["drive"], title=t, playlist=name, index=i,
                        prefix=f"{i:0{width}d} - ", created=ph["created"] - 0.001 * i + 0.5)
            POOL.submit(run_job, j)
        with LOCK:
            JOBS.pop(ph["id"], None)
    except Exception as e:
        log.exception("Loi doc playlist")
        set_job(ph, status="error", error=str(e)[-300:])
    save_history()


def do_upload(j):
    prev = j["status"]
    try:
        if not drive_upload.is_configured():
            raise RuntimeError("Chua ket noi Google Drive")
        set_job(j, status="uploading", percent=0, error="")
        path = OUT / j["id"] / j["file"]
        link, public = drive_upload.upload(path, lambda p: set_job(j, percent=round(p, 1)))
        set_job(j, status="done", percent=100, drive_link=link, drive_public=public)
    except Exception as e:
        log.exception("Loi upload Drive")
        set_job(j, status="done", error="Drive: " + str(e)[-300:])
    save_history()


MEDIA_EXT = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".mp3", ".m4a", ".opus", ".ogg", ".wav", ".flac", ".aac"}


def _launch_explorer(args: str):
    """Chay explorer.exe tren man hinh nguoi dung dang dang nhap.
    Dich vu chay bang SYSTEM (session 0) nen phai tao tien trinh trong session cua nguoi dung."""
    import ctypes
    from ctypes import wintypes as wt

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    sess = wt.DWORD()
    k32.ProcessIdToSessionId(os.getpid(), ctypes.byref(sess))
    cmd = f'explorer.exe {args}'
    if sess.value != 0:  # chay trong phien nguoi dung (vd. chay tay)
        import subprocess
        subprocess.Popen(cmd)
        return

    wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    uenv = ctypes.WinDLL("userenv", use_last_error=True)
    k32.WTSGetActiveConsoleSessionId.restype = wt.DWORD
    sid = k32.WTSGetActiveConsoleSessionId()
    if sid == 0xFFFFFFFF:
        raise RuntimeError("Chua co ai dang nhap Windows tren may nay")

    class STARTUPINFO(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("lpReserved", wt.LPWSTR), ("lpDesktop", wt.LPWSTR),
                    ("lpTitle", wt.LPWSTR), ("dwX", wt.DWORD), ("dwY", wt.DWORD),
                    ("dwXSize", wt.DWORD), ("dwYSize", wt.DWORD), ("dwXCountChars", wt.DWORD),
                    ("dwYCountChars", wt.DWORD), ("dwFillAttribute", wt.DWORD), ("dwFlags", wt.DWORD),
                    ("wShowWindow", wt.WORD), ("cbReserved2", wt.WORD), ("lpReserved2", ctypes.c_void_p),
                    ("hStdInput", wt.HANDLE), ("hStdOutput", wt.HANDLE), ("hStdError", wt.HANDLE)]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("hProcess", wt.HANDLE), ("hThread", wt.HANDLE),
                    ("dwProcessId", wt.DWORD), ("dwThreadId", wt.DWORD)]

    wts.WTSQueryUserToken.argtypes = [wt.ULONG, ctypes.POINTER(wt.HANDLE)]
    uenv.CreateEnvironmentBlock.argtypes = [ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.BOOL]
    uenv.DestroyEnvironmentBlock.argtypes = [ctypes.c_void_p]
    adv.CreateProcessAsUserW.argtypes = [
        wt.HANDLE, wt.LPCWSTR, wt.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wt.BOOL, wt.DWORD,
        ctypes.c_void_p, wt.LPCWSTR, ctypes.POINTER(STARTUPINFO), ctypes.POINTER(PROCESS_INFORMATION)]
    k32.CloseHandle.argtypes = [wt.HANDLE]

    tok = wt.HANDLE()
    if not wts.WTSQueryUserToken(sid, ctypes.byref(tok)):
        raise ctypes.WinError(ctypes.get_last_error())
    env = ctypes.c_void_p()
    have_env = bool(uenv.CreateEnvironmentBlock(ctypes.byref(env), tok, False))
    try:
        si = STARTUPINFO()
        si.cb = ctypes.sizeof(si)
        si.lpDesktop = "winsta0\\default"
        pi = PROCESS_INFORMATION()
        buf = ctypes.create_unicode_buffer(cmd)
        ok = adv.CreateProcessAsUserW(tok, None, buf, None, None, False, 0x400,
                                      env if have_env else None, None, ctypes.byref(si), ctypes.byref(pi))
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())
        k32.CloseHandle(pi.hProcess)
        k32.CloseHandle(pi.hThread)
    finally:
        if have_env:
            uenv.DestroyEnvironmentBlock(env)
        k32.CloseHandle(tok)


def open_job_file(j, reveal: bool):
    path = (OUT / j["id"] / j["file"]).resolve()
    if OUT.resolve() not in path.parents or not path.is_file():
        raise RuntimeError("Khong thay file tren may (co the da bi xoa)")
    if reveal:
        _launch_explorer(f'/select,"{path}"')
    elif path.suffix.lower() in MEDIA_EXT:
        _launch_explorer(f'"{path}"')
    else:
        raise RuntimeError("Chi mo duoc file video/audio, hay dung 'Mo vi tri file'")


def public_job(j):
    return {k: v for k, v in j.items()}


def state():
    with LOCK:
        jobs = sorted(JOBS.values(), key=lambda x: x["created"], reverse=True)
    return {
        "jobs": [public_job(j) for j in jobs],
        "drive": {"has_creds": drive_upload.has_creds(), "connected": drive_upload.is_configured()},
        "telegram": {"token": bool(bot.TOKEN), "username": read_env().get("BOT_USERNAME", ""),
                     "allowed": sorted(bot.ALLOWED),
                     "denied": [d for d in bot.DENIED.values() if d["id"] not in bot.ALLOWED]},
        "settings": {"download_dir": str(bot.DOWNLOAD_DIR), "cookies_file": bot.COOKIES,
                     "ytdlp": ytdlp_version()},
        "app": {"version": updater.app_version(), "frozen": FROZEN},
        "dir": str(OUT),
    }


class H(BaseHTTPRequestHandler):
    server_version = "MISADownloadTool"

    def log_message(self, fmt, *a):
        pass

    # ---- helpers
    def _host_ok(self):
        return self.headers.get("Host", "") in HOSTS

    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if "Cache-Control" not in (extra or {}):
            self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, to):
        self.send_response(302)
        self.send_header("Location", to)
        self.end_headers()

    def _json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    # ---- GET
    def do_GET(self):
        if not self._host_ok():
            return self._send(403, "Forbidden", "text/plain")
        u = urlparse(self.path)
        p = u.path
        try:
            if p in ("/", "/index.html"):
                return self._send(200, (RES / "web" / "index.html").read_bytes(), "text/html; charset=utf-8")
            if p.startswith("/mds/"):
                return self._static(p[5:])
            if p == "/api/state":
                return self._send(200, state())
            if p.startswith("/files/"):
                return self._file(p)
            if p == "/drive/login":
                if not drive_upload.has_creds():
                    return self._redirect("/?drive=nocreds")
                return self._redirect(drive_upload.start_login(f"http://localhost:{PORT}/drive/callback"))
            if p == "/drive/callback":
                q = parse_qs(u.query)
                if "error" in q:
                    return self._redirect("/?drive=denied")
                drive_upload.finish_login(q["state"][0], f"http://localhost:{PORT}{self.path}")
                return self._redirect("/?drive=ok")
        except Exception as e:
            log.exception("GET %s", p)
            return self._send(500, {"error": str(e)[-300:]})
        self._send(404, "Not found", "text/plain")

    def _static(self, rel):
        """Tai nguyen MISA Design System (token, font Inter, icon) trong web/mds."""
        base = (RES / "web" / "mds").resolve()
        f = (base / unquote(rel)).resolve()
        ctype = {".css": "text/css; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml",
                 ".png": "image/png"}.get(f.suffix.lower())
        if not ctype or base not in f.parents or not f.is_file():
            return self._send(404, "Not found", "text/plain")
        self._send(200, f.read_bytes(), ctype, {"Cache-Control": "public, max-age=3600"})

    def _file(self, p):
        parts = unquote(p).split("/")  # '', 'files', id, name
        if len(parts) != 4 or not re.fullmatch(r"[0-9a-f]{8}", parts[2]):
            return self._send(404, "Not found", "text/plain")
        f = (OUT / parts[2] / parts[3]).resolve()
        if OUT.resolve() not in f.parents or not f.is_file():
            return self._send(404, "Not found", "text/plain")
        size = f.stat().st_size
        start, end, code = 0, size - 1, 200
        m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = int(m.group(2)) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            end = min(end, size - 1)
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", mimetypes.guess_type(f.name)[0] or "application/octet-stream")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(f.name))
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionError):
                    break
                left -= len(chunk)

    # ---- POST
    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-Requested-With") != "xuong":
            return self._send(403, {"error": "Forbidden"})
        p = urlparse(self.path).path
        try:
            if p == "/api/download":
                d = self._json()
                mode = d.get("mode", "best")
                if mode not in MODES:
                    return self._send(400, {"error": "Kieu tai khong hop le"})
                urls = re.findall(r"https?://\S+", d.get("urls", ""))
                if not urls:
                    return self._send(400, {"error": "Khong thay link nao (can bat dau bang http)"})
                ids = []
                for url in urls[:50]:
                    pure = bot.is_playlist_page(url)
                    whole = pure or (bool(d.get("playlist")) and bool(bot.playlist_id(url)))
                    j = new_job(url, mode, d.get("drive"))
                    if whole:
                        j["title"] = "Dang doc playlist ..."
                        POOL.submit(expand_job, j, not pure)
                    else:
                        POOL.submit(run_job, j)
                    ids.append(j["id"])
                save_history()
                return self._send(200, {"ids": ids})
            m = re.fullmatch(r"/api/job/([0-9a-f]{8})/(drive|delete|open|reveal)", p)
            if m:
                j = JOBS.get(m.group(1))
                if not j:
                    return self._send(404, {"error": "Khong co tac vu"})
                if m.group(2) in ("open", "reveal"):
                    if not j.get("file"):
                        return self._send(400, {"error": "Chua co file"})
                    try:
                        open_job_file(j, m.group(2) == "reveal")
                    except Exception as e:
                        log.exception("Loi mo file")
                        return self._send(400, {"error": str(e)[-200:]})
                elif m.group(2) == "drive":
                    if not j.get("file"):
                        return self._send(400, {"error": "Chua co file"})
                    POOL.submit(do_upload, j)
                else:
                    if j["status"] in ("downloading", "processing", "uploading"):
                        return self._send(400, {"error": "Dang chay, chua xoa duoc"})
                    shutil.rmtree(OUT / j["id"], ignore_errors=True)
                    with LOCK:
                        JOBS.pop(j["id"], None)
                    save_history()
                return self._send(200, {"ok": True})
            if p == "/api/drive/creds":
                drive_upload.save_creds(self._json().get("text", ""))
                return self._send(200, {"ok": True})
            if p == "/api/telegram/token":
                token = (self._json().get("token") or "").strip()
                if not token:  # go bo token
                    set_env({"TELEGRAM_BOT_TOKEN": None, "BOT_USERNAME": None})
                    self._send(200, {"ok": True})
                    return restart_soon()
                name = tg_getme(token)
                set_env({"TELEGRAM_BOT_TOKEN": token, "BOT_USERNAME": name})
                self._send(200, {"ok": True, "username": name})
                return restart_soon()
            if p in ("/api/telegram/allow", "/api/telegram/revoke"):
                uid = int(self._json().get("id"))
                if p.endswith("allow"):
                    bot.ALLOWED.add(uid)
                    bot.DENIED.pop(uid, None)
                else:
                    bot.ALLOWED.discard(uid)
                set_env({"ALLOWED_USER_IDS": ",".join(map(str, sorted(bot.ALLOWED)))})
                return self._send(200, {"ok": True})
            if p == "/api/settings":
                d = self._json()
                upd = {}
                if "download_dir" in d and d["download_dir"].strip():
                    dd = Path(d["download_dir"].strip())
                    dd.mkdir(parents=True, exist_ok=True)
                    (dd / ".w").write_text("x")
                    (dd / ".w").unlink()
                    upd["DOWNLOAD_DIR"] = str(dd)
                if "cookies_file" in d:
                    cf = d["cookies_file"].strip()
                    if cf and not Path(cf).is_file():
                        raise ValueError("Khong tim thay file cookies: " + cf)
                    upd["COOKIES_FILE"] = cf
                set_env(upd)
                self._send(200, {"ok": True})
                return restart_soon()
            if p == "/api/ytdlp/update":
                try:
                    changed, text = updater.update()
                except Exception as e:
                    return self._send(400, {"error": "Khong cap nhat duoc: " + str(e)[-200:]})
                self._send(200, {"ok": True, "changed": changed, "message": text})
                if changed:
                    restart_soon()
                return
            if p == "/api/app/check":
                return self._send(200, updater.check_app(force=bool(self._json().get("force"))))
            if p == "/api/app/update":
                try:
                    latest = updater.install_app()
                except Exception as e:
                    log.warning("Cap nhat ung dung loi: %s", e)
                    return self._send(400, {"error": str(e)[-300:]})
                log.info("Da khoi chay bo cai ban %s", latest)
                return self._send(200, {"ok": True, "latest": latest})
            if p == "/api/restart":
                self._send(200, {"ok": True})
                threading.Timer(1.0, lambda: os._exit(3)).start()  # run_bot.ps1 tu chay lai
                return
            if p == "/api/drive/disconnect":
                drive_upload.disconnect()
                return self._send(200, {"ok": True})
        except (ValueError, KeyError) as e:
            return self._send(400, {"error": str(e)[-300:]})
        except Exception as e:
            log.exception("POST %s", p)
            return self._send(500, {"error": str(e)[-300:]})
        self._send(404, {"error": "Not found"})


def serve():
    OUT.mkdir(parents=True, exist_ok=True)
    load_history()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    log.info("MISA Download Tool: http://localhost:%d", PORT)
    srv.serve_forever()
