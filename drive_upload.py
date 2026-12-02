"""Google Drive (scope drive.file): dang nhap, upload, tra ve link chia se, don file cu.

Dang nhap qua trang web Xuong Download (muc Google Drive) hoac `python drive_auth.py`.
"""
import datetime as dt
import json
import logging
import os
import threading
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

os.environ.setdefault("OAUTHLIB_INSECURE_TRANSPORT", "1")  # callback http://localhost
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")

BASE = Path(__file__).resolve().parent
CREDS_FILE = BASE / "credentials.json"
TOKEN_FILE = BASE / "drive_token.json"
SCOPES = ["https://www.googleapis.com/auth/drive.file"]
FOLDER_NAME = "yt-dlp-bot"
log = logging.getLogger("drive")

_flows: dict[str, Flow] = {}
_lock = threading.Lock()


def has_creds() -> bool:
    return CREDS_FILE.exists()


def is_configured() -> bool:
    return TOKEN_FILE.exists()


def save_creds(text: str) -> None:
    """Luu credentials.json (OAuth client loai Desktop hoac Web) sau khi kiem tra."""
    data = json.loads(text)
    c = data.get("installed") or data.get("web")
    if not c or not c.get("client_id") or not c.get("client_secret"):
        raise ValueError("File khong phai OAuth client (thieu client_id / client_secret)")
    CREDS_FILE.write_text(json.dumps(data), encoding="utf-8")


def disconnect() -> None:
    TOKEN_FILE.unlink(missing_ok=True)


def start_login(redirect_uri: str) -> str:
    flow = Flow.from_client_secrets_file(str(CREDS_FILE), SCOPES, redirect_uri=redirect_uri)
    url, state = flow.authorization_url(access_type="offline", prompt="consent")
    with _lock:
        _flows[state] = flow
    return url


def finish_login(state: str, full_url: str) -> None:
    with _lock:
        flow = _flows.pop(state, None)
    if not flow:
        raise RuntimeError("Phien dang nhap het han, hay bam Dang nhap Google lai.")
    flow.fetch_token(authorization_response=full_url)
    TOKEN_FILE.write_text(flow.credentials.to_json(), encoding="utf-8")


def account_email() -> str:
    try:
        svc = _service()
        return svc.about().get(fields="user(emailAddress)").execute()["user"]["emailAddress"]
    except Exception:
        return ""


def _service():
    creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds.valid:
        creds.refresh(Request())
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _folder_id(svc) -> str:
    q = (f"name='{FOLDER_NAME}' and mimeType='application/vnd.google-apps.folder' "
         "and trashed=false")
    r = svc.files().list(q=q, fields="files(id)", pageSize=1).execute()
    if r["files"]:
        return r["files"][0]["id"]
    f = svc.files().create(body={"name": FOLDER_NAME,
                                 "mimeType": "application/vnd.google-apps.folder"},
                           fields="id").execute()
    return f["id"]


def upload(path: Path, on_progress=None) -> tuple[str, bool]:
    """Tra ve (link, public). public=False neu to chuc chan chia se cong khai."""
    svc = _service()
    media = MediaFileUpload(str(path), resumable=True, chunksize=32 * 1024 * 1024)
    req = svc.files().create(body={"name": path.name, "parents": [_folder_id(svc)]},
                             media_body=media, fields="id,webViewLink")
    resp = None
    while resp is None:
        status, resp = req.next_chunk(num_retries=5)
        if status and on_progress:
            on_progress(status.progress() * 100)
    public = True
    try:
        svc.permissions().create(fileId=resp["id"],
                                 body={"type": "anyone", "role": "reader"}).execute()
    except Exception as e:  # Google Workspace co the chan chia se ra ngoai
        log.warning("Khong dat duoc quyen cong khai: %s", e)
        public = False
    return resp["webViewLink"], public


def cleanup(days: int = 7) -> int:
    """Xoa file bot da upload cu hon `days` ngay de khong day Drive."""
    svc = _service()
    cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
    q = f"'{_folder_id(svc)}' in parents and trashed=false and createdTime < '{cutoff}'"
    n = 0
    page = None
    while True:
        r = svc.files().list(q=q, fields="nextPageToken,files(id)", pageToken=page).execute()
        for f in r["files"]:
            svc.files().delete(fileId=f["id"]).execute()
            n += 1
        page = r.get("nextPageToken")
        if not page:
            return n
