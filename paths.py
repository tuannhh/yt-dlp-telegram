"""Duong dan chung + doc/ghi file cau hinh .env.

- FROZEN: dang chay tu ban .exe (PyInstaller).
- APP: thu muc chua ma nguon (hoac thu muc cai dat khi la .exe).
- RES: thu muc chua tai nguyen di kem (web/...); khi la .exe nam trong _internal.
- DATA: thu muc ghi du lieu (.env, token Drive, lich su, log). Mac dinh = thu muc ma nguon;
  ban .exe dung %ProgramData%\\XuongDownload; doi bang bien XD_DATA.
"""
import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    APP = Path(sys.executable).resolve().parent
    RES = Path(getattr(sys, "_MEIPASS", APP))
    _default_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "XuongDownload"
    # ffmpeg, ffprobe, node di kem ban cai: dua vao PATH de yt-dlp tu tim
    os.environ["PATH"] = str(APP / "bin") + os.pathsep + os.environ.get("PATH", "")
else:
    APP = RES = Path(__file__).resolve().parent
    _default_data = APP
DATA = Path(os.environ.get("XD_DATA") or _default_data)
try:
    (DATA / "logs").mkdir(parents=True, exist_ok=True)
except OSError:
    pass
ENV_FILE = DATA / ".env"
try:
    VERSION = (RES / "VERSION").read_text(encoding="utf-8").strip()  # ban phat hanh, vd 2026.12.17.1
except OSError:
    VERSION = "0"
YTDLP_ZIP = DATA / "yt-dlp-update.zip"  # ban yt-dlp moi hon ban dong goi (chi dung cho .exe)


def _use_ytdlp_override():
    """Ban .exe: neu da tai yt-dlp moi vao YTDLP_ZIP thi uu tien no thay cho ban dong goi san."""
    import importlib.machinery
    import zipfile
    try:
        with zipfile.ZipFile(YTDLP_ZIP) as z:
            z.getinfo("yt_dlp/version.py")
    except Exception:
        return

    class _Override:
        def find_spec(self, name, path=None, target=None):
            if name == "yt_dlp" or name.startswith("yt_dlp."):
                return importlib.machinery.PathFinder.find_spec(name, [str(YTDLP_ZIP)] if path is None else path)
            return None

    sys.meta_path.insert(0, _Override())


if FROZEN:
    _use_ytdlp_override()


def read_env() -> dict:
    d = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                d[k.strip()] = v.strip()
    return d


def set_env(updates: dict) -> None:
    """Cap nhat cac khoa trong .env (giu nguyen khoa khac). Gia tri None/'' = xoa khoa."""
    d = read_env()
    for k, v in updates.items():
        if v in (None, ""):
            d.pop(k, None)
        else:
            d[k] = str(v)
    ENV_FILE.parent.mkdir(parents=True, exist_ok=True)
    ENV_FILE.write_text("\n".join(f"{k}={v}" for k, v in d.items()) + "\n", encoding="utf-8")
