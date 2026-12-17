"""Cap nhat yt-dlp (site doi lien tuc nen can ban moi).

- Chay tu ma nguon: git pull trong thu muc yt-dlp.
- Ban .exe: tai ban zipapp moi nhat tu GitHub vao paths.YTDLP_ZIP (lan khoi dong sau se dung ban nay).
"""
import re
import subprocess
import urllib.request
import zipfile

from paths import APP, FROZEN, YTDLP_ZIP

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
        return False, f"Dang dung ban moi nhat ({cur})"
    tmp.replace(YTDLP_ZIP)
    return True, f"Da tai yt-dlp {new} (dang dung {cur})"
