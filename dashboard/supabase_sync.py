import json
import os
import unicodedata
import urllib.parse
import urllib.request

BUCKET = "expedients"


def _safe_name(name: str) -> str:
    norm = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return norm.replace(" ", "_") or "document.bin"


def _cfg():
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_KEY", "").strip()
    return (url, key) if (url and key) else (None, None)


def _req(method: str, full_url: str, key: str, body: bytes | None = None, content_type: str = "application/json"):
    headers = {"Authorization": f"Bearer {key}", "apikey": key, "Content-Type": content_type}
    if method == "POST" and "/object/" in full_url and "/list/" not in full_url:
        headers["x-upsert"] = "true"
    req = urllib.request.Request(full_url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def upload_file(exp_id: str, stage: str, filename: str, raw_bytes: bytes) -> bool:
    url, key = _cfg()
    if not url:
        return False
    try:
        path = urllib.parse.quote(f"exp_{exp_id}/etapa_{stage}/{_safe_name(filename)}")
        _req("POST", f"{url}/storage/v1/object/{BUCKET}/{path}", key, raw_bytes, "application/octet-stream")
        return True
    except Exception:
        return False


def list_files(exp_id: str, stage: str) -> list[str] | None:
    url, key = _cfg()
    if not url:
        return None
    try:
        payload = json.dumps({"prefix": f"exp_{exp_id}/etapa_{stage}/", "limit": 100}).encode("utf-8")
        raw = _req("POST", f"{url}/storage/v1/object/list/{BUCKET}", key, payload)
        items = json.loads(raw.decode("utf-8"))
        return sorted([it["name"] for it in items if it.get("name") and not it["name"].endswith("/")])
    except Exception:
        return None


def download_file(exp_id: str, stage: str, filename: str) -> bytes | None:
    url, key = _cfg()
    if not url:
        return None
    try:
        path = urllib.parse.quote(f"exp_{exp_id}/etapa_{stage}/{filename}")
        return _req("GET", f"{url}/storage/v1/object/{BUCKET}/{path}", key)
    except Exception:
        return None


def delete_file(exp_id: str, stage: str, filename: str) -> bool:
    url, key = _cfg()
    if not url:
        return False
    try:
        payload = json.dumps({"prefixes": [f"exp_{exp_id}/etapa_{stage}/{filename}"]}).encode("utf-8")
        _req("DELETE", f"{url}/storage/v1/object/{BUCKET}", key, payload)
        return True
    except Exception:
        return False
