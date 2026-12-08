import io
import json
import os
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseUpload

SCOPES = ["https://www.googleapis.com/auth/drive"]


def get_service():
    raw_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    root_folder = os.environ.get("DRIVE_FOLDER_ID", "").strip()
    if not raw_json or not root_folder:
        return None, None
    info = json.loads(raw_json)
    creds = service_account.Credentials.from_service_account_info(info, scopes=SCOPES)
    return build("drive", "v3", credentials=creds, cache_discovery=False), root_folder


def _get_or_create_folder(service, name: str, parent_id: str) -> str:
    q = f"name='{name}' and '{parent_id}' in parents and mimeType='application/vnd.google-apps.folder' and trashed=false"
    res = service.files().list(q=q, fields="files(id, name)").execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]
    meta = {"name": name, "mimeType": "application/vnd.google-apps.folder", "parents": [parent_id]}
    folder = service.files().create(body=meta, fields="id").execute()
    return folder["id"]


def upload_to_drive(exp_id: str, stage: str, filename: str, raw_bytes: bytes) -> bool:
    try:
        service, root_id = get_service()
        if not service:
            return False
        exp_folder = _get_or_create_folder(service, f"exp_{exp_id}", root_id)
        stage_folder = _get_or_create_folder(service, f"etapa_{stage}", exp_folder)
        media = MediaIoBaseUpload(io.BytesIO(raw_bytes), mimetype="application/octet-stream", resumable=False)
        meta = {"name": filename, "parents": [stage_folder]}
        service.files().create(body=meta, media_body=media, fields="id").execute()
        return True
    except Exception:
        return False


def list_drive_files(exp_id: str, stage: str) -> list[str] | None:
    try:
        service, root_id = get_service()
        if not service:
            return None
        exp_folder = _get_or_create_folder(service, f"exp_{exp_id}", root_id)
        stage_folder = _get_or_create_folder(service, f"etapa_{stage}", exp_folder)
        q = f"'{stage_folder}' in parents and trashed=false"
        res = service.files().list(q=q, fields="files(id, name)").execute()
        return [f["name"] for f in res.get("files", [])]
    except Exception:
        return None
