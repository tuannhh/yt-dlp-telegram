"""Dang nhap Google Drive mot lan: mo trinh duyet de ban cap quyen, luu drive_token.json."""
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

from drive_upload import CREDS_FILE, SCOPES, TOKEN_FILE

if not CREDS_FILE.exists():
    sys.exit(f"Thieu {CREDS_FILE}. Tao OAuth client (Desktop app) tren Google Cloud roi tai file JSON ve day.")
flow = InstalledAppFlow.from_client_secrets_file(str(CREDS_FILE), SCOPES)
creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
print("Da luu", TOKEN_FILE)
