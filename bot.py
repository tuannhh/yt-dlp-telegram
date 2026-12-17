"""Bot Telegram tai video/audio bang yt-dlp.

Gui link -> chon: Video tot nhat / 1080p / 720p / MP3 320k / Audio goc.
Chi nhung user co ID trong ALLOWED_USER_IDS (file .env) moi duoc dung.
"""
import asyncio
import logging
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from dotenv import load_dotenv
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (Application, CallbackQueryHandler, CommandHandler,
                          ContextTypes, MessageHandler, filters)
import yt_dlp

import drive_upload
import updater
from paths import APP as BASE, DATA, ENV_FILE, FROZEN

load_dotenv(ENV_FILE)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ALLOWED = {int(x) for x in re.findall(r"\d+", os.getenv("ALLOWED_USER_IDS", ""))}
DENIED: dict[int, dict] = {}        # nguoi la vua nhan bot (de web cho phep bang 1 cu click)
if FROZEN:  # ban .exe chay bang SYSTEM: Public\Videos moi nguoi dung may deu mo duoc
    _default_dl = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / "Videos" / "MISA Download Tool"
else:
    _default_dl = Path(r"D:\yt-dlp-downloads") if Path("D:/").exists() else DATA / "downloads"
DOWNLOAD_DIR = Path(os.getenv("DOWNLOAD_DIR") or _default_dl)
API_BASE = os.getenv("TELEGRAM_API_BASE", "").strip()  # vd http://localhost:8081 (Bot API server local)
MAX_MB = int(os.getenv("MAX_UPLOAD_MB", "1990" if API_BASE else "49"))
COOKIES = os.getenv("COOKIES_FILE", "").strip()
URL_RE = re.compile(r"https?://\S+")

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("ytbot")
logging.getLogger("httpx").setLevel(logging.WARNING)

JOBS: dict[str, dict] = {}          # id -> {url, title, duration, uid}
BIG: dict[str, dict] = {}           # id -> {path, kind, duration, title} (file qua lon)
SEM = asyncio.Semaphore(2)


def base_opts(outdir: Path) -> dict:
    o = {
        "outtmpl": str(outdir / "%(title).150B [%(id)s].%(ext)s"),
        "restrictfilenames": False,
        "windowsfilenames": True,
        "noplaylist": True,
        "quiet": True,
        "noprogress": True,
        "no_warnings": True,
        "js_runtimes": {"node": {"path": None}},
        "retries": 5,
        "fragment_retries": 5,
        "concurrent_fragment_downloads": 4,
    }
    if COOKIES and Path(COOKIES).exists():
        o["cookiefile"] = COOKIES
    return o


def mode_opts(mode: str) -> dict:
    if mode == "best":  # chat luong cao nhat, gop thanh mp4
        return {"format": "bv*+ba/b", "merge_output_format": "mp4",
                "postprocessors": [{"key": "FFmpegMetadata"}]}
    if mode in ("1080", "720"):  # uu tien h264 de Telegram phat truc tiep
        h = int(mode)
        return {"format": f"bv*[height<={h}]+ba/b[height<={h}]",
                "format_sort": ["vcodec:h264", "res", "acodec:aac"],
                "merge_output_format": "mp4",
                "postprocessors": [{"key": "FFmpegMetadata"}]}
    if mode == "mp3":
        return {"format": "ba/b",
                "postprocessors": [
                    {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "320"},
                    {"key": "FFmpegMetadata"}]}
    if mode == "audio":  # am thanh goc tot nhat, khong re-encode (m4a/opus)
        return {"format": "ba/b", "postprocessors": [
            {"key": "FFmpegExtractAudio", "preferredcodec": "best"},
            {"key": "FFmpegMetadata"}]}
    raise ValueError(mode)


VIMEO_RE = re.compile(r"^https?://(?:www\.)?vimeo\.com/(\d+)(?:/([0-9a-f]{10}))?/?(?:[?#].*)?$")


def normalize_url(url: str) -> str:
    """Vimeo: trang vimeo.com/<id> doi dang nhap, con trang player nhung thi tai duoc video cong khai."""
    m = VIMEO_RE.match(url)
    if m:
        h = f"?h={m.group(2)}" if m.group(2) else ""
        return f"https://player.vimeo.com/video/{m.group(1)}{h}"
    return url


def fetch_info(url: str) -> dict:
    url = normalize_url(url)
    # extract_flat: neu la playlist thi chi lay danh sach (nhanh), khong lay chi tiet tung video
    with yt_dlp.YoutubeDL({**base_opts(DOWNLOAD_DIR), "skip_download": True,
                           "extract_flat": "in_playlist"}) as y:
        return y.extract_info(url, download=False)


LIST_RE = re.compile(r"[?&]list=([\w-]+)")
MAX_PLAYLIST = int(os.getenv("MAX_PLAYLIST", "300"))


def playlist_id(url: str):
    """ID playlist YouTube trong link (bo qua 'mix' tu dong RD...)."""
    m = LIST_RE.search(url)
    if not m or m.group(1).startswith("RD"):
        return None
    return m.group(1)


def is_playlist_page(url: str) -> bool:
    """Link dang youtube.com/playlist?list=... (tai ca danh sach)."""
    return bool(playlist_id(url)) and "/playlist" in url


def playlist_page_url(url: str) -> str:
    return f"https://www.youtube.com/playlist?list={playlist_id(url)}"


def playlist_items(info: dict) -> list[tuple[str, str]]:
    """[(url, tieu de)] cua cac video hop le trong playlist."""
    out = []
    for e in info.get("entries") or []:
        if not e:
            continue
        title = e.get("title") or ""
        if title in ("[Private video]", "[Deleted video]"):
            continue
        u = e.get("url") or e.get("webpage_url")
        if not u and e.get("id") and (e.get("ie_key") or "").lower() == "youtube":
            u = f"https://www.youtube.com/watch?v={e['id']}"
        if u and u.startswith("http"):
            out.append((u, title or u))
    return out


def do_download(url: str, mode: str, outdir: Path, hooks=None, pp_hooks=None, prefix: str = "") -> Path:
    url = normalize_url(url)
    outdir.mkdir(parents=True, exist_ok=True)
    opts = {**base_opts(outdir), **mode_opts(mode)}
    if prefix:
        opts["outtmpl"] = str(outdir / (prefix + "%(title).150B [%(id)s].%(ext)s"))
    if hooks:
        opts["progress_hooks"] = [hooks]
    if pp_hooks:
        opts["postprocessor_hooks"] = [pp_hooks]
    with yt_dlp.YoutubeDL(opts) as y:
        y.extract_info(url, download=True)
    files = [p for p in outdir.iterdir() if p.is_file() and p.suffix not in (".part", ".ytdl")]
    if not files:
        raise RuntimeError("Khong tim thay file sau khi tai")
    return max(files, key=lambda p: p.stat().st_size)


def compress(path: Path, duration: float, kind: str) -> Path:
    """Nen file xuong duoi gioi han upload bang ffmpeg."""
    total_bits = MAX_MB * 1024 * 1024 * 8 * 0.93
    out = path.with_name(path.stem + " (nen)" + (".mp4" if kind == "video" else ".mp3"))
    if kind == "video":
        abr = 128_000
        vbr = int(total_bits / duration - abr)
        if vbr < 100_000:
            raise RuntimeError("Video qua dai de nen xuong dung luong nay.")
        cmd = ["ffmpeg", "-y", "-i", str(path), "-c:v", "libx264", "-preset", "medium",
               "-b:v", str(vbr), "-maxrate", str(int(vbr * 1.3)), "-bufsize", str(vbr * 2),
               "-vf", "scale='min(1920,iw)':-2", "-c:a", "aac", "-b:a", str(abr),
               "-movflags", "+faststart", str(out)]
    else:
        abr = int(total_bits / duration)
        if abr < 32_000:
            raise RuntimeError("Audio qua dai de nen xuong dung luong nay.")
        cmd = ["ffmpeg", "-y", "-i", str(path), "-vn", "-c:a", "libmp3lame",
               "-b:a", str(min(abr, 320_000)), str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError("ffmpeg loi: " + r.stderr[-300:])
    return out


def fmt_dur(sec) -> str:
    if not sec:
        return "?"
    sec = int(sec)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def allowed(update: Update) -> bool:
    u = update.effective_user
    return bool(u) and u.id in ALLOWED


async def deny(update: Update):
    u = update.effective_user
    log.warning("Tu choi user id=%s username=%s ten=%s", u.id, u.username, u.full_name)
    DENIED[u.id] = {"id": u.id, "name": u.full_name, "username": u.username or "", "time": time.time()}
    while len(DENIED) > 10:
        DENIED.pop(next(iter(DENIED)))
    if not ALLOWED:
        await update.effective_message.reply_text(
            f"Bot chua duoc cau hinh nguoi dung. ID Telegram cua ban la: {u.id}\n"
            "Mo MISA Download Tool tren may tinh (http://localhost:4800), muc Telegram, bam \"Cho phep\" ben canh ID cua ban.")
    else:
        log.warning("Tu choi user %s", u.id)
        await update.effective_message.reply_text("Ban khong co quyen dung bot nay.")


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not allowed(update):
        return await deny(update)
    await update.message.reply_text(
        "Gui cho minh link video (YouTube, TikTok, Facebook, X, Instagram, ...).\n"
        "Minh se hoi ban muon tai video chat luong cao nhat hay chi lay audio.\n\n"
        f"Gioi han gui file: {MAX_MB} MB (file lon hon se co nut nen lai).\n"
        "Link playlist YouTube: tai ca danh sach.\n"
        "/update - cap nhat yt-dlp   /restart - khoi dong lai   /id - xem ID cua ban")


async def cmd_id(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"ID Telegram cua ban: {update.effective_user.id}")


async def cmd_update(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not allowed(update):
        return await deny(update)
    msg = await update.message.reply_text("Dang cap nhat yt-dlp ...")
    try:
        changed, text = await asyncio.to_thread(updater.update)
    except Exception as e:
        return await msg.edit_text("Loi: " + str(e)[-500:])
    await msg.edit_text("OK: " + text + ("\nBot se khoi dong lai de ap dung." if changed else ""))
    if changed:
        os._exit(3)  # run_bot.ps1 / app.py se tu chay lai


async def show_playlist(msg, url: str, info: dict):
    jid = uuid.uuid4().hex[:8]
    items = playlist_items(info)
    if not items:
        return await msg.edit_text("Playlist trống hoặc không đọc được video nào.")
    JOBS[jid] = {"url": url, "title": info.get("title") or url, "items": items[:MAX_PLAYLIST]}
    n = len(JOBS[jid]["items"])
    extra = f"\n(Chỉ lấy {MAX_PLAYLIST} video đầu)" if len(items) > MAX_PLAYLIST else ""
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"📃 Cả {n} video — tốt nhất", callback_data=f"pl:best|{jid}")],
        [InlineKeyboardButton("📃 1080p", callback_data=f"pl:1080|{jid}"),
         InlineKeyboardButton("📃 720p", callback_data=f"pl:720|{jid}")],
        [InlineKeyboardButton("📃 MP3 320k", callback_data=f"pl:mp3|{jid}"),
         InlineKeyboardButton("📃 Audio gốc", callback_data=f"pl:audio|{jid}")],
    ])
    return await msg.edit_text(f"📃 Playlist: {JOBS[jid]['title']}\n{n} video{extra}\n\nChọn kiểu tải cho cả danh sách:",
                               reply_markup=kb)


async def cmd_restart(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not allowed(update):
        return await deny(update)
    await update.message.reply_text("Đang khởi động lại bot + MISA Download Tool (khoảng 20 giây) ...")
    await asyncio.sleep(1)
    os._exit(3)  # run_bot.ps1 tu chay lai


async def on_link(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not allowed(update):
        return await deny(update)
    m = URL_RE.search(update.message.text or "")
    if not m:
        return
    url = m.group(0)
    msg = await update.message.reply_text("Dang doc thong tin link ...")
    try:
        info = await asyncio.to_thread(fetch_info, url)
    except Exception as e:
        return await msg.edit_text(f"Khong doc duoc link:\n{str(e)[-400:]}")
    if info.get("_type") == "playlist":
        return await show_playlist(msg, url, info)
    jid = uuid.uuid4().hex[:8]
    JOBS[jid] = {"url": url, "title": info.get("title") or url,
                 "duration": info.get("duration") or 0}
    h = max((f.get("height") or 0 for f in info.get("formats", [])), default=0)
    rows = [
        [InlineKeyboardButton(f"🎬 Video tốt nhất ({h}p)" if h else "🎬 Video tốt nhất", callback_data=f"best|{jid}")],
        [InlineKeyboardButton("🎬 1080p", callback_data=f"1080|{jid}"),
         InlineKeyboardButton("🎬 720p", callback_data=f"720|{jid}")],
        [InlineKeyboardButton("🎵 MP3 320k", callback_data=f"mp3|{jid}"),
         InlineKeyboardButton("🎵 Audio gốc", callback_data=f"audio|{jid}")],
    ]
    if playlist_id(url):  # link video co kem playlist
        JOBS[jid]["plurl"] = playlist_page_url(url)
        rows.append([InlineKeyboardButton("📃 Tải cả playlist chứa video này", callback_data=f"plurl|{jid}")])
    await msg.edit_text(f"{JOBS[jid]['title']}\n⏱ {fmt_dur(JOBS[jid]['duration'])}\n\nChọn kiểu tải:",
                        reply_markup=InlineKeyboardMarkup(rows))


async def send_file(msg, ctx, chat_id: int, path: Path, kind: str, title: str, duration: float):
    size_mb = path.stat().st_size / 1024 / 1024
    if size_mb > MAX_MB and drive_upload.is_configured():
        await msg.edit_text(f"File {size_mb:.0f} MB quá lớn cho Telegram, đang tải lên Google Drive ...")
        try:
            link, public = await asyncio.to_thread(drive_upload.upload, path)
            note = "" if public else "\n(Tổ chức chặn chia sẻ công khai: chỉ tài khoản Drive của bạn mở được link này.)"
            await ctx.bot.send_message(chat_id, f"{title}\n{size_mb:.0f} MB — {link}{note}")
            await msg.delete()
            return True
        except Exception as e:
            log.exception("Loi upload Drive")
            await msg.edit_text(f"Upload Google Drive lỗi: {str(e)[-300:]}")
    if size_mb > MAX_MB:
        bid = uuid.uuid4().hex[:8]
        BIG[bid] = {"path": path, "kind": kind, "duration": duration, "title": title}
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(f"Nén xuống ≤ {MAX_MB} MB và gửi", callback_data=f"cmp|{bid}")]])
        await msg.edit_text(
            f"File {size_mb:.0f} MB vượt giới hạn gửi của Telegram ({MAX_MB} MB).\n"
            f"Bản gốc đã lưu trên máy tại:\n{path}", reply_markup=kb)
        return False
    await msg.edit_text(f"Đang gửi ({size_mb:.1f} MB) ...")
    kw = dict(chat_id=chat_id, read_timeout=600, write_timeout=600, connect_timeout=60, pool_timeout=60)
    with open(path, "rb") as f:
        ext = path.suffix.lower()
        if kind == "video" and ext == ".mp4":
            await ctx.bot.send_video(video=f, caption=title[:900], supports_streaming=True, filename=path.name, **kw)
        elif kind == "audio" and ext in (".mp3", ".m4a"):
            await ctx.bot.send_audio(audio=f, title=title[:100], filename=path.name, **kw)
        else:
            await ctx.bot.send_document(document=f, caption=title[:900], filename=path.name, **kw)
    await msg.delete()
    return True


async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not allowed(update):
        return await q.answer("Không có quyền", show_alert=True)
    await q.answer()
    action, jid = q.data.split("|", 1)
    chat_id = q.message.chat_id
    msg = q.message

    if action == "cmp":
        b = BIG.pop(jid, None)
        if not b:
            return await msg.edit_text("Phiên đã hết hạn, hãy gửi lại link.")
        await msg.edit_text("Đang nén bằng ffmpeg, có thể mất vài phút ...")
        try:
            out = await asyncio.to_thread(compress, b["path"], b["duration"], b["kind"])
            ok = await send_file(msg, ctx, chat_id, out, b["kind"], b["title"], b["duration"])
            if ok:
                shutil.rmtree(b["path"].parent, ignore_errors=True)
        except Exception as e:
            await msg.edit_text(f"Lỗi: {str(e)[-400:]}")
        return

    job = JOBS.get(jid)
    if not job:
        return await msg.edit_text("Phiên đã hết hạn, hãy gửi lại link.")

    if action == "plurl":  # doi link video -> link playlist roi hien lai menu
        await msg.edit_text("Đang đọc playlist ...")
        try:
            info = await asyncio.to_thread(fetch_info, job["plurl"])
            if info.get("_type") != "playlist":
                return await msg.edit_text("Không đọc được playlist này.")
            return await show_playlist(msg, job["plurl"], info)
        except Exception as e:
            return await msg.edit_text(f"Không đọc được playlist:\n{str(e)[-300:]}")

    if action.startswith("pl:"):
        return await run_playlist(msg, ctx, chat_id, job, jid, action[3:])

    await msg.edit_text(f"⏳ Đang chờ tải: {job['title']}")
    outdir = DOWNLOAD_DIR / jid
    kind = "audio" if action in ("mp3", "audio") else "video"
    try:
        async with SEM:
            await msg.edit_text(f"⬇️ Đang tải: {job['title']}")
            t0 = time.time()
            path = await asyncio.to_thread(do_download, job["url"], action, outdir)
            log.info("Tai xong %s trong %.0fs", path.name, time.time() - t0)
        ok = await send_file(msg, ctx, chat_id, path, kind, job["title"], job["duration"])
        if ok:
            shutil.rmtree(outdir, ignore_errors=True)
    except Exception as e:
        log.exception("Loi tai")
        await msg.edit_text(f"Lỗi khi tải:\n{str(e)[-400:]}")


async def run_playlist(msg, ctx, chat_id: int, job: dict, jid: str, mode: str):
    items = job["items"]
    n = len(items)
    kind = "audio" if mode in ("mp3", "audio") else "video"
    await msg.edit_text(f"📃 {job['title']}\nBắt đầu tải {n} video, từng file sẽ được gửi khi xong.")
    ok_n = fail = 0
    for i, (u, t) in enumerate(items, 1):
        st = await ctx.bot.send_message(chat_id, f"[{i}/{n}] ⬇️ {t}")
        outdir = DOWNLOAD_DIR / uuid.uuid4().hex[:8]
        try:
            async with SEM:
                path = await asyncio.to_thread(do_download, u, mode, outdir)
            if await send_file(st, ctx, chat_id, path, kind, t, 0):
                shutil.rmtree(outdir, ignore_errors=True)
            ok_n += 1
        except Exception as e:
            fail += 1
            log.exception("Loi tai %s", u)
            await st.edit_text(f"[{i}/{n}] Lỗi: {t}\n{str(e)[-200:]}")
    await ctx.bot.send_message(chat_id, f"✅ Xong playlist «{job['title']}»: {ok_n}/{n} video" + (f", {fail} lỗi" if fail else ""))


def cleanup_old():
    """Xoa thu muc tai cu hon 3 ngay."""
    if not DOWNLOAD_DIR.exists():
        return
    for d in DOWNLOAD_DIR.iterdir():
        try:
            if d.is_dir() and re.fullmatch(r"[0-9a-f]{8}", d.name) and time.time() - d.stat().st_mtime > 3 * 86400:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def main():
    if not TOKEN:
        sys.exit("Chua co token Telegram - mo http://localhost:4800 va nhap o muc Telegram")
    DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    cleanup_old()
    if drive_upload.is_configured():
        try:
            log.info("Google Drive: da xoa %d file cu", drive_upload.cleanup(7))
        except Exception as e:
            log.warning("Google Drive cleanup loi: %s", e)
    else:
        log.info("Google Drive chua cau hinh (chay drive_auth.py) - file lon se khong gui duoc link")
    b =Application.builder().token(TOKEN)
    if API_BASE:
        b = b.base_url(f"{API_BASE}/bot").base_file_url(f"{API_BASE}/file/bot").local_mode(True)
    app = b.build()
    app.add_handler(CommandHandler(["start", "help"], cmd_start))
    app.add_handler(CommandHandler("id", cmd_id))
    app.add_handler(CommandHandler("update", cmd_update))
    app.add_handler(CommandHandler("restart", cmd_restart))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_link))
    log.info("Bot khoi dong. Nguoi dung duoc phep: %s | gioi han %s MB", sorted(ALLOWED) or "CHUA CO", MAX_MB)
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()
