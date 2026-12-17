"""Cap nhat yt-dlp va chinh ung dung.

yt-dlp (site doi lien tuc nen can ban moi):
- Chay tu ma nguon: git pull trong thu muc yt-dlp.
- Ban .exe: tai ban zipapp moi nhat tu GitHub vao paths.YTDLP_ZIP (lan khoi dong sau se dung ban nay).

Ung dung: so ban dang dung (file VERSION) voi GitHub Releases cua REPO; ban .exe tai bo cai moi roi chay ngam.
"""
import hashlib
import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from paths import APP, DATA, FROZEN, VERSION, YTDLP_ZIP

URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"


def _ver_tuple(v: str):
    return tuple(int(x) for x in re.findall(r"\d+", v))


def current_version() -> str:
    try:
        import yt_dlp.version
        return yt_dlp.version.__version__
    except Exception:
        return ""


def update() -> tuple[bool, str]:
    """Tra ve (co_thay_doi, thong_bao). Co thay doi nghia la can khoi dong lai de ap dung."""
    if not FROZEN:
        r = subprocess.run(["git", "-C", str(APP / "yt-dlp"), "pull", "--ff-only"],
                           capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip()[-400:]
        if r.returncode != 0:
            raise RuntimeError(out)
        return "Already up to date" not in r.stdout, out
    tmp = YTDLP_ZIP.with_suffix(".tmp")
    req = urllib.request.Request(URL, headers={"User-Agent": "MISADownloadTool"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        f.write(r.read())
    try:
        with zipfile.ZipFile(tmp) as z:
            new = re.search(r"__version__\s*=\s*'([^']+)'", z.read("yt_dlp/version.py").decode()).group(1)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("File tai ve khong phai yt-dlp hop le")
    cur = current_version()
    if cur and _ver_tuple(new) <= _ver_tuple(cur):
        tmp.unlink(missing_ok=True)
        return False, f"Đang dùng bản mới nhất ({cur})"
    tmp.replace(YTDLP_ZIP)
    return True, f"Da tai yt-dlp {new} (dang dung {cur})"


# ───────────────────────── Cap nhat chinh ung dung tu GitHub Releases ─────────────────────────
REPO = "tuannhh/yt-dlp-telegram"
RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET_RE = re.compile(r"^MISADownloadTool-Setup-[\d.]+\.exe$")
UPDATE_DIR = DATA / "update"
UPDATE_TASK = "MISADownloadToolUpdate"
_cache = {"t": 0.0, "v": None}


def _open(url: str, accept: str, timeout: int = 30):
    h = {"User-Agent": "MISADownloadTool", "Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
    return urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout)


def app_version() -> str:
    return VERSION


def check_app(force: bool = False) -> dict:
    """Hoi GitHub ban phat hanh moi nhat. Ket qua giu 10 phut de khong cham gioi han 60 yeu cau/gio."""
    if not force and _cache["v"] and time.time() - _cache["t"] < 600 and _cache["v"].get("current") == VERSION:
        return _cache["v"]
    res = {"current": VERSION, "latest": "", "newer": False, "notes": "", "url": "", "asset": None, "error": ""}
    try:
        with _open(RELEASE_API, "application/vnd.github+json") as r:
            rel = json.load(r)
        tag = str(rel.get("tag_name", "")).lstrip("vV")
        res["latest"], res["url"] = tag, rel.get("html_url", "")
        res["notes"] = (rel.get("body") or "").strip()[:800]
        for a in rel.get("assets", []):
            if ASSET_RE.match(a.get("name", "")):
                res["asset"] = {"name": a["name"], "url": a["browser_download_url"], "size": a.get("size", 0), "digest": a.get("digest") or ""}
                break
        res["newer"] = bool(tag) and _ver_tuple(tag) > _ver_tuple(VERSION)
        if res["newer"] and not res["asset"]:
            res["error"] = "Bản mới không có file cài đặt .exe đính kèm"
            res["newer"] = False
    except urllib.error.HTTPError as e:
        if e.code == 404:
            res["error"] = "Chưa có bản phát hành nào trên GitHub"
        elif e.code in (401, 403):
            res["error"] = "GitHub từ chối (quá giới hạn số lần hỏi). Thử lại sau ít phút"
        else:
            res["error"] = f"GitHub trả lời lỗi {e.code}"
    except (OSError, ValueError):
        res["error"] = "Không kết nối được GitHub, kiểm tra mạng"
    _cache.update(t=time.time(), v=res)
    return res


def _download_installer(asset: dict):
    UPDATE_DIR.mkdir(parents=True, exist_ok=True)
    for old in UPDATE_DIR.glob("MISADownloadTool-Setup-*.exe*"):
        old.unlink(missing_ok=True)
    dest = UPDATE_DIR / asset["name"]
    part = dest.with_suffix(".part")
    sha = hashlib.sha256()
    n = 0
    with _open(asset["url"], "application/octet-stream", timeout=60) as r, open(part, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
            sha.update(chunk)
            n += len(chunk)
    ok = n > 1_000_000 and (not asset.get("size") or n == asset["size"])
    dg = asset.get("digest", "")
    if dg.startswith("sha256:") and dg[7:].lower() != sha.hexdigest():
        ok = False
    if ok:
        with open(part, "rb") as f:
            ok = f.read(2) == b"MZ"
    if not ok:
        part.unlink(missing_ok=True)
        raise RuntimeError("File cài đặt tải về bị lỗi hoặc không khớp, kiểm tra mạng rồi thử lại")
    part.replace(dest)
    return dest


def install_app() -> str:
    """Tai bo cai moi nhat va chay no ngam bang tac vu mot lan (SYSTEM). Bo cai tu dung ung dung cu, chep de, dang ky lai tac vu."""
    if not FROZEN:
        raise RuntimeError("Chỉ cập nhật tự động được với bản cài bằng .exe. Chạy từ mã nguồn thì dùng git pull")
    info = check_app(force=True)
    if info["error"]:
        raise RuntimeError(info["error"])
    if not info["newer"]:
        raise RuntimeError(f"Đang dùng bản mới nhất ({VERSION})")
    setup = _download_installer(info["asset"])
    log = UPDATE_DIR / "setup.log"
    script = UPDATE_DIR / "run_update.ps1"
    for p in (setup, log, script):
        if "'" in str(p):
            raise RuntimeError("Đường dẫn chứa ký tự không hỗ trợ")
    script.write_text(
        f"$ErrorActionPreference='Continue'\n"
        f"Start-Process -FilePath '{setup}' -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/NOCANCEL','/LOG={log}' -Wait\n"
        f"Unregister-ScheduledTask -TaskName '{UPDATE_TASK}' -Confirm:$false -ErrorAction SilentlyContinue\n",
        encoding="utf-8")
    reg = (
        f"$a=New-ScheduledTaskAction -Execute 'powershell.exe' -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"{script}\"';"
        f"$p=New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest;"
        f"$s=New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 30);"
        f"Register-ScheduledTask -TaskName '{UPDATE_TASK}' -Action $a -Principal $p -Settings $s -Force | Out-Null;"
        f"Start-ScheduledTask -TaskName '{UPDATE_TASK}'"
    )
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", reg],
                       capture_output=True, text=True, creationflags=0x08000000)  # CREATE_NO_WINDOW
    if r.returncode != 0:
        raise RuntimeError("Không khởi chạy được bộ cài: " + (r.stderr or r.stdout).strip()[-200:])
    return info["latest"]
