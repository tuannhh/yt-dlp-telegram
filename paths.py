"""Duong dan chung + doc/ghi file cau hinh .env.

- APP/RES: thu muc chua ma nguon.
- DATA: thu muc ghi du lieu (.env, token Drive, lich su). Mac dinh = thu muc ma nguon; doi bang bien XD_DATA.
"""
import os
import sys
from pathlib import Path

APP = RES = Path(__file__).resolve().parent
DATA = Path(os.environ.get("XD_DATA") or APP)
try:
    (DATA / "logs").mkdir(parents=True, exist_ok=True)
except OSError:
    pass
ENV_FILE = DATA / ".env"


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
