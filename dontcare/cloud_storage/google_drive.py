"""Google Drive Cloud Storage Sync & .gguf Model Vault (OAuth 2.0).

Features:
- Accepts Web Application OAuth Client ID & Client Secret (or pasted/loaded ``credentials.json``).
- Generates OAuth 2.0 auth URL with redirect URI ``http://localhost`` and offline refresh token.
- Exchanges authorization codes, refreshes access tokens automatically, and stores secrets with
  mode ``0600`` (never returned in plaintext by public endpoints).
- Automatically finds or creates ``DontCareAI_Cloud_Storage`` and its ``Models/`` subfolder.
- Offloads completed session logs, screenshots/screen recordings, and exported backups.
- Optional ``auto_clean_local`` deletes local files older than 24 hours ONLY after verified upload.
- 1-click ``.gguf`` Model Vault offload and on-demand download back to local device storage.

Note on OAuth scope:
Google requires a valid Drive OAuth scope URI such as
``https://www.googleapis.com/auth/drive.file`` (a bare ``https://googleapis.com`` string is
rejected by Google's authorization endpoint).
"""

from __future__ import annotations

import json
import os
import secrets
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
DRIVE_API_BASE = "https://www.googleapis.com/drive/v3"
DRIVE_UPLOAD_URL = "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart"

DEFAULT_REDIRECT_URI = "http://localhost"
DRIVE_SCOPE = "https://www.googleapis.com/auth/drive.file"
ROOT_FOLDER_NAME = "DontCareAI_Cloud_Storage"
MODELS_SUBFOLDER = "Models"
SYNC_EXTENSIONS = {".log", ".jsonl", ".txt", ".png", ".jpg", ".jpeg", ".webp", ".mp4", ".webm", ".zip"}


class GoogleDriveError(RuntimeError):
    """Raised when Google Drive OAuth, quota, upload, or download operations fail."""


def _mask_secret(value: str) -> str:
    s = value.strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}...{s[-4:]}"


def parse_google_credentials_json(raw: dict[str, Any] | str) -> tuple[str, str, str]:
    """Parse Google Cloud ``credentials.json`` (supports ``web`` or ``installed`` block).

    Returns ``(client_id, client_secret, redirect_uri)``.
    """
    data = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(data, dict):
        raise GoogleDriveError("Invalid credentials.json format.")
    block = data.get("web") or data.get("installed") or data
    if not isinstance(block, dict):
        raise GoogleDriveError("credentials.json must contain a 'web' or 'installed' object.")
    client_id = str(block.get("client_id", "")).strip()
    client_secret = str(block.get("client_secret", "")).strip()
    if not client_id or not client_secret:
        raise GoogleDriveError("credentials.json is missing client_id or client_secret.")
    redirects = block.get("redirect_uris")
    redirect_uri = DEFAULT_REDIRECT_URI
    if isinstance(redirects, list) and redirects:
        redirect_uri = str(redirects[0]).strip() or DEFAULT_REDIRECT_URI
    return client_id, client_secret, redirect_uri


def _http_json(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    req = Request(url, data=data, method=method, headers=headers or {})
    with urlopen(req, timeout=timeout) as resp:  # noqa: S310 — fixed Google OAuth/Drive HTTPS endpoints
        body = resp.read().decode("utf-8")
        return json.loads(body) if body else {}


class GoogleDriveStore:
    """Manages per-user Google Drive OAuth credentials, sync state, and .gguf Model Vault."""

    def __init__(self, user_dir: Path) -> None:
        self.user_dir = Path(user_dir)
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.user_dir / "google_drive_config.json"

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
        return raw if isinstance(raw, dict) else {}

    def _save(self, data: dict[str, Any]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)

    def public_status(self) -> dict[str, Any]:
        d = self._load()
        client_id = str(d.get("client_id", ""))
        client_secret = str(d.get("client_secret", ""))
        refresh_token = str(d.get("refresh_token", ""))
        connected = bool(refresh_token)
        return {
            "configured": bool(client_id and client_secret),
            "client_id": client_id,
            "client_secret_masked": _mask_secret(client_secret),
            "redirect_uri": str(d.get("redirect_uri") or DEFAULT_REDIRECT_URI),
            "scope": DRIVE_SCOPE,
            "connected": connected,
            "account_email": str(d.get("account_email", "")),
            "root_folder_name": ROOT_FOLDER_NAME,
            "root_folder_id": str(d.get("root_folder_id", "")),
            "models_folder_id": str(d.get("models_folder_id", "")),
            "auto_clean_local": bool(d.get("auto_clean_local", False)),
            "quota": d.get("quota") or {"limit_bytes": 0, "used_bytes": 0, "available_bytes": 0},
            "last_sync_at": float(d.get("last_sync_at", 0.0)),
            "last_sync_uploaded": int(d.get("last_sync_uploaded", 0)),
            "last_sync_freed_bytes": int(d.get("last_sync_freed_bytes", 0)),
            "pending_state": bool(d.get("pending_state")),
        }

    def save_credentials(
        self,
        *,
        client_id: str = "",
        client_secret: str = "",
        redirect_uri: str = DEFAULT_REDIRECT_URI,
        credentials_json: str | dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if credentials_json:
            cid, csec, redir = parse_google_credentials_json(credentials_json)
        else:
            cid = client_id.strip()
            csec = client_secret.strip()
            redir = redirect_uri.strip() or DEFAULT_REDIRECT_URI
        if not cid or not csec:
            raise GoogleDriveError("Google OAuth Client ID and Client Secret are required.")
        d = self._load()
        d["client_id"] = cid
        d["client_secret"] = csec
        d["redirect_uri"] = redir
        self._save(d)
        return self.public_status()

    def update_settings(self, *, auto_clean_local: bool) -> dict[str, Any]:
        d = self._load()
        d["auto_clean_local"] = bool(auto_clean_local)
        self._save(d)
        return self.public_status()

    def start_oauth_flow(self, redirect_uri: str | None = None) -> dict[str, Any]:
        d = self._load()
        client_id = str(d.get("client_id", "")).strip()
        if not client_id:
            raise GoogleDriveError("Save your Google OAuth Client ID and Client Secret first.")
        redir = (redirect_uri or str(d.get("redirect_uri") or DEFAULT_REDIRECT_URI)).strip()
        state = secrets.token_urlsafe(24)
        params = {
            "client_id": client_id,
            "redirect_uri": redir,
            "response_type": "code",
            "scope": DRIVE_SCOPE,
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        url = f"{AUTHORIZE_URL}?{urlencode(params)}"
        d["pending_state"] = state
        d["redirect_uri"] = redir
        self._save(d)
        return {
            "auth_url": url,
            "state": state,
            "redirect_uri": redir,
            "scope": DRIVE_SCOPE,
        }

    def exchange_code(
        self,
        *,
        code: str,
        state: str = "",
        redirect_uri: str | None = None,
    ) -> dict[str, Any]:
        d = self._load()
        client_id = str(d.get("client_id", "")).strip()
        client_secret = str(d.get("client_secret", "")).strip()
        if not client_id or not client_secret:
            raise GoogleDriveError("Google OAuth Client ID and Client Secret are not configured.")
        expected = str(d.get("pending_state", ""))
        if expected and state and state != expected:
            raise GoogleDriveError("OAuth state mismatch. Please restart 'Connect Google Drive'.")
        cleaned_code = code.strip()
        if not cleaned_code:
            raise GoogleDriveError("Authorization code is required.")
        redir = (redirect_uri or str(d.get("redirect_uri") or DEFAULT_REDIRECT_URI)).strip()
        payload = urlencode(
            {
                "code": cleaned_code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redir,
                "grant_type": "authorization_code",
            }
        ).encode("utf-8")
        try:
            tok = _http_json(
                TOKEN_URL,
                method="POST",
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except Exception as exc:  # noqa: BLE001
            raise GoogleDriveError(f"OAuth code exchange failed: {exc}") from exc

        access_token = str(tok.get("access_token", ""))
        refresh_token = str(tok.get("refresh_token", "") or d.get("refresh_token", ""))
        if not access_token:
            raise GoogleDriveError("Google did not return an access_token.")
        d.update(
            {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "expires_at": time.time() + float(tok.get("expires_in", 3600)) - 60,
                "pending_state": "",
            }
        )
        self._save(d)
        try:
            self.ensure_folders()
            self.refresh_quota()
        except Exception:  # noqa: BLE001 — folders/quota can retry on next sync
            pass
        return self.public_status()

    def disconnect(self) -> dict[str, Any]:
        d = self._load()
        for key in (
            "access_token",
            "refresh_token",
            "expires_at",
            "account_email",
            "root_folder_id",
            "models_folder_id",
            "quota",
            "pending_state",
        ):
            d.pop(key, None)
        self._save(d)
        return self.public_status()

    def _access_token(self) -> str:
        d = self._load()
        tok = str(d.get("access_token", ""))
        expires_at = float(d.get("expires_at", 0.0))
        if tok and time.time() < expires_at:
            return tok
        refresh_token = str(d.get("refresh_token", ""))
        if not refresh_token:
            raise GoogleDriveError("Google Drive is not connected. Connect your account first.")
        payload = urlencode(
            {
                "client_id": str(d.get("client_id", "")),
                "client_secret": str(d.get("client_secret", "")),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            }
        ).encode("utf-8")
        try:
            refreshed = _http_json(
                TOKEN_URL,
                method="POST",
                data=payload,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        except Exception as exc:  # noqa: BLE001
            raise GoogleDriveError(f"Failed to refresh Google Drive token: {exc}") from exc
        new_tok = str(refreshed.get("access_token", ""))
        if not new_tok:
            raise GoogleDriveError("Token refresh returned no access_token.")
        d["access_token"] = new_tok
        d["expires_at"] = time.time() + float(refreshed.get("expires_in", 3600)) - 60
        self._save(d)
        return new_tok

    def _find_or_create_folder(self, name: str, parent_id: str | None = None) -> str:
        token = self._access_token()
        headers = {"Authorization": f"Bearer {token}"}
        q_parts = [
            f"name = '{name}'",
            "mimeType = 'application/vnd.google-apps.folder'",
            "trashed = false",
        ]
        if parent_id:
            q_parts.append(f"'{parent_id}' in parents")
        query = urlencode({"q": " and ".join(q_parts), "fields": "files(id,name)", "pageSize": 1})
        res = _http_json(f"{DRIVE_API_BASE}/files?{query}", headers=headers)
        files = res.get("files") or []
        if files and files[0].get("id"):
            return str(files[0]["id"])

        meta: dict[str, Any] = {
            "name": name,
            "mimeType": "application/vnd.google-apps.folder",
        }
        if parent_id:
            meta["parents"] = [parent_id]
        created = _http_json(
            f"{DRIVE_API_BASE}/files?fields=id,name",
            method="POST",
            data=json.dumps(meta).encode("utf-8"),
            headers={**headers, "Content-Type": "application/json"},
        )
        fid = str(created.get("id", ""))
        if not fid:
            raise GoogleDriveError(f"Could not create Google Drive folder '{name}'.")
        return fid

    def ensure_folders(self) -> dict[str, str]:
        d = self._load()
        root_id = str(d.get("root_folder_id", "")) or self._find_or_create_folder(ROOT_FOLDER_NAME)
        models_id = str(d.get("models_folder_id", "")) or self._find_or_create_folder(
            MODELS_SUBFOLDER, parent_id=root_id
        )
        d["root_folder_id"] = root_id
        d["models_folder_id"] = models_id
        self._save(d)
        return {"root_folder_id": root_id, "models_folder_id": models_id}

    def refresh_quota(self) -> dict[str, Any]:
        token = self._access_token()
        res = _http_json(
            f"{DRIVE_API_BASE}/about?fields=user(emailAddress),storageQuota(limit,usage)",
            headers={"Authorization": f"Bearer {token}"},
        )
        sq = res.get("storageQuota") or {}
        limit_b = int(sq.get("limit", 0) or 0)
        used_b = int(sq.get("usage", 0) or 0)
        quota = {
            "limit_bytes": limit_b,
            "used_bytes": used_b,
            "available_bytes": max(0, limit_b - used_b) if limit_b else 0,
        }
        email = str((res.get("user") or {}).get("emailAddress", ""))
        d = self._load()
        d["quota"] = quota
        if email:
            d["account_email"] = email
        self._save(d)
        return quota

    def upload_file(self, local_path: Path, *, to_models: bool = False) -> dict[str, Any]:
        path = Path(local_path)
        if not path.is_file():
            raise GoogleDriveError(f"File not found: {path}")
        folders = self.ensure_folders()
        parent_id = folders["models_folder_id"] if to_models else folders["root_folder_id"]
        token = self._access_token()
        boundary = f"dontcare_{secrets.token_hex(8)}"
        metadata = json.dumps({"name": path.name, "parents": [parent_id]}).encode("utf-8")
        content = path.read_bytes()
        body = (
            f"--{boundary}\r\n"
            "Content-Type: application/json; charset=UTF-8\r\n\r\n"
        ).encode("utf-8") + metadata + (
            f"\r\n--{boundary}\r\n"
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")

        res = _http_json(
            f"{DRIVE_UPLOAD_URL}&fields=id,name,size",
            method="POST",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": f"multipart/related; boundary={boundary}",
            },
            timeout=120,
        )
        file_id = str(res.get("id", ""))
        if not file_id:
            raise GoogleDriveError(f"Google Drive upload did not return a file ID for {path.name}.")
        return {
            "id": file_id,
            "name": str(res.get("name", path.name)),
            "size": int(res.get("size", len(content)) or len(content)),
            "verified": True,
        }

    def list_local_gguf(self, search_root: Path) -> list[dict[str, Any]]:
        root = Path(search_root)
        if not root.exists():
            return []
        out: list[dict[str, Any]] = []
        for p in root.rglob("*.gguf"):
            if p.is_file():
                st = p.stat()
                out.append({"name": p.name, "path": str(p), "size_bytes": st.st_size})
        return sorted(out, key=lambda x: x["name"].lower())

    def list_cloud_models(self) -> list[dict[str, Any]]:
        d = self._load()
        if not d.get("refresh_token"):
            return []
        folders = self.ensure_folders()
        token = self._access_token()
        q = urlencode(
            {
                "q": f"'{folders['models_folder_id']}' in parents and trashed = false",
                "fields": "files(id,name,size,modifiedTime)",
                "pageSize": 100,
            }
        )
        res = _http_json(f"{DRIVE_API_BASE}/files?{q}", headers={"Authorization": f"Bearer {token}"})
        return [
            {
                "id": str(f.get("id", "")),
                "name": str(f.get("name", "")),
                "size_bytes": int(f.get("size", 0) or 0),
                "modified_time": str(f.get("modifiedTime", "")),
            }
            for f in (res.get("files") or [])
        ]

    def download_model(self, file_id: str, dest_dir: Path, filename: str) -> dict[str, Any]:
        token = self._access_token()
        dest = Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        safe_name = Path(filename).name
        target = dest / safe_name
        req = Request(
            f"{DRIVE_API_BASE}/files/{file_id}?alt=media",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urlopen(req, timeout=300) as resp:  # noqa: S310 — fixed Google Drive HTTPS endpoint
            target.write_bytes(resp.read())
        return {"name": safe_name, "path": str(target), "size_bytes": target.stat().st_size}

    def sync_and_free_local(
        self,
        data_dir: Path,
        *,
        max_age_hours: float = 24.0,
    ) -> dict[str, Any]:
        """Upload logs, screenshots, recordings, and backups; optionally clean verified >24h files."""
        d = self._load()
        auto_clean = bool(d.get("auto_clean_local", False))
        now = time.time()
        cutoff = now - (max_age_hours * 3600.0)
        uploaded: list[dict[str, Any]] = []
        freed_bytes = 0
        deleted_files: list[str] = []

        scan_dirs = [data_dir / sub for sub in ("logs", "screenshots", "recordings", "backups")]
        for folder in scan_dirs:
            if not folder.is_dir():
                continue
            for item in folder.iterdir():
                if not item.is_file() or item.suffix.lower() not in SYNC_EXTENSIONS:
                    continue
                res = self.upload_file(item, to_models=False)
                uploaded.append(res)
                if auto_clean and res.get("verified") and item.stat().st_mtime < cutoff:
                    sz = item.stat().st_size
                    item.unlink(missing_ok=True)
                    freed_bytes += sz
                    deleted_files.append(item.name)

        d["last_sync_at"] = now
        d["last_sync_uploaded"] = len(uploaded)
        d["last_sync_freed_bytes"] = freed_bytes
        self._save(d)
        return {
            "uploaded_count": len(uploaded),
            "uploaded": uploaded,
            "auto_clean_local": auto_clean,
            "deleted_count": len(deleted_files),
            "freed_bytes": freed_bytes,
            "synced_at": now,
        }
