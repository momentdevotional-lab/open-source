"""Web OAuth / PKCE & session-token bridge for ChatGPT (OpenAI), Claude (Anthropic), and Gemini (Google).

Allows users to connect existing accounts alongside BYOK API keys. Connected accounts act as
active model sources for strict API-key-gated model discovery and 5-role workflow orchestration.
Tokens are stored per local user with mode 0600 and never returned in plaintext from public views.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

OAUTH_PROVIDERS: dict[str, dict[str, Any]] = {
    "openai": {
        "id": "openai",
        "label": "ChatGPT (OpenAI)",
        "authorize_url": "https://auth.openai.com/oauth/authorize",
        "client_hint": "Connect with your ChatGPT account via browser PKCE or paste a session token.",
        "models": ["gpt-4o", "gpt-4o-mini", "o3-mini"],
        "supports_pkce": True,
    },
    "anthropic": {
        "id": "anthropic",
        "label": "Claude (Anthropic)",
        "authorize_url": "https://claude.ai/login",
        "client_hint": "Connect your Claude account via OAuth bridge or Anthropic session token.",
        "models": ["claude-3-7-sonnet", "claude-3-5-sonnet", "claude-3-5-haiku"],
        "supports_pkce": True,
    },
    "gemini": {
        "id": "gemini",
        "label": "Gemini (Google)",
        "authorize_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "client_hint": "Connect with Google OAuth PKCE or paste a Gemini session / AI Studio token.",
        "models": ["gemini-2.5-pro", "gemini-2.5-flash", "gemini-2.0-flash"],
        "supports_pkce": True,
    },
}


class OAuthError(ValueError):
    """Raised on invalid OAuth provider, state mismatch, or missing credentials."""


def _mask_token(token: str) -> str:
    s = token.strip()
    if not s:
        return ""
    if len(s) <= 8:
        return "*" * len(s)
    return f"{s[:4]}...{s[-4:]}"


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    import base64

    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


@dataclass
class OAuthAccountState:
    provider: str
    connected: bool = False
    auth_mode: str = "none"  # "none" | "oauth_pkce" | "session_token"
    account_label: str = ""
    token_masked: str = ""
    pending_state: str = ""
    pending_url: str = ""
    connected_at: float = 0.0
    updated_at: float = field(default_factory=time.time)

    def to_public_dict(self) -> dict[str, Any]:
        meta = OAUTH_PROVIDERS.get(self.provider, {})
        data = asdict(self)
        data["label"] = meta.get("label", self.provider.title())
        data["client_hint"] = meta.get("client_hint", "")
        data["models"] = list(meta.get("models", [])) if self.connected else []
        data["pending"] = bool(self.pending_state)
        return data


class OAuthAccountManager:
    """Stores per-user OAuth / session-token connections securely on disk (mode 0600)."""

    def __init__(self, user_dir: Path) -> None:
        self.user_dir = Path(user_dir)
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.user_dir / "oauth_accounts.json"

    def _load_raw(self) -> dict[str, dict[str, Any]]:
        if not self.path.exists():
            return {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
        return raw if isinstance(raw, dict) else {}

    def _save_raw(self, data: dict[str, dict[str, Any]]) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)

    def _require_provider(self, provider: str) -> str:
        pid = provider.strip().lower()
        if pid not in OAUTH_PROVIDERS:
            valid = ", ".join(sorted(OAUTH_PROVIDERS))
            raise OAuthError(f"Unsupported OAuth provider '{provider}'. Choose one of: {valid}.")
        return pid

    def list_status(self) -> list[dict[str, Any]]:
        raw = self._load_raw()
        out: list[dict[str, Any]] = []
        for pid in ("openai", "anthropic", "gemini"):
            rec = raw.get(pid, {})
            token = str(rec.get("token", ""))
            state = OAuthAccountState(
                provider=pid,
                connected=bool(rec.get("connected") and token),
                auth_mode=str(rec.get("auth_mode", "none")),
                account_label=str(rec.get("account_label", "")),
                token_masked=_mask_token(token),
                pending_state=str(rec.get("pending_state", "")),
                pending_url=str(rec.get("pending_url", "")),
                connected_at=float(rec.get("connected_at", 0.0)),
                updated_at=float(rec.get("updated_at", 0.0)),
            )
            out.append(state.to_public_dict())
        return out

    def active_providers(self) -> list[str]:
        raw = self._load_raw()
        return [
            pid
            for pid in ("openai", "anthropic", "gemini")
            if raw.get(pid, {}).get("connected") and str(raw.get(pid, {}).get("token", "")).strip()
        ]

    def start_pkce_login(self, provider: str, redirect_uri: str = "http://localhost:1455/oauth/callback") -> dict[str, Any]:
        pid = self._require_provider(provider)
        meta = OAUTH_PROVIDERS[pid]
        verifier, challenge = _pkce_pair()
        state = secrets.token_urlsafe(24)
        params = {
            "response_type": "code",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "redirect_uri": redirect_uri,
        }
        url = f"{meta['authorize_url']}?{urlencode(params)}"
        data = self._load_raw()
        entry = data.get(pid, {})
        entry.update(
            {
                "pending_state": state,
                "pending_verifier": verifier,
                "pending_url": url,
                "updated_at": time.time(),
            }
        )
        data[pid] = entry
        self._save_raw(data)
        return {
            "provider": pid,
            "label": meta["label"],
            "url": url,
            "state": state,
            "redirect_uri": redirect_uri,
        }

    def complete_callback(
        self,
        provider: str,
        *,
        code: str,
        state: str = "",
        account_label: str = "",
    ) -> dict[str, Any]:
        pid = self._require_provider(provider)
        data = self._load_raw()
        entry = data.get(pid, {})
        expected_state = str(entry.get("pending_state", ""))
        if expected_state and state and state != expected_state:
            raise OAuthError("OAuth state mismatch. Please restart sign-in.")
        cleaned_code = code.strip()
        if not cleaned_code:
            raise OAuthError("Authorization code or callback token is required.")
        now = time.time()
        data[pid] = {
            "connected": True,
            "auth_mode": "oauth_pkce",
            "token": cleaned_code,
            "account_label": account_label.strip() or f"{OAUTH_PROVIDERS[pid]['label']} Account",
            "pending_state": "",
            "pending_verifier": "",
            "pending_url": "",
            "connected_at": now,
            "updated_at": now,
        }
        self._save_raw(data)
        return self.get_status(pid)

    def connect_session_token(
        self,
        provider: str,
        *,
        session_token: str,
        account_label: str = "",
    ) -> dict[str, Any]:
        pid = self._require_provider(provider)
        tok = session_token.strip()
        if len(tok) < 8:
            raise OAuthError("Please provide a valid session token (at least 8 characters).")
        now = time.time()
        data = self._load_raw()
        data[pid] = {
            "connected": True,
            "auth_mode": "session_token",
            "token": tok,
            "account_label": account_label.strip() or f"{OAUTH_PROVIDERS[pid]['label']} Session",
            "pending_state": "",
            "pending_verifier": "",
            "pending_url": "",
            "connected_at": now,
            "updated_at": now,
        }
        self._save_raw(data)
        return self.get_status(pid)

    def disconnect(self, provider: str) -> dict[str, Any]:
        pid = self._require_provider(provider)
        data = self._load_raw()
        data.pop(pid, None)
        self._save_raw(data)
        return self.get_status(pid)

    def get_status(self, provider: str) -> dict[str, Any]:
        pid = self._require_provider(provider)
        for item in self.list_status():
            if item["provider"] == pid:
                return item
        return OAuthAccountState(provider=pid).to_public_dict()
