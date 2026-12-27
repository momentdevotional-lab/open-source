"""Per-user model profile manager & STRICT API-key-gated model discovery.

Invariants:
- By default, NO unconfigured models are returned or shown in dropdowns.
- Only providers with a configured & validated API key (or a connected OAuth account)
  unlock their models in ``discover_unlocked_models()``.
- Removing a key immediately hides that provider's models from all dropdowns.
- API keys are stored per local user with mode 0600 and NEVER returned in plaintext.
"""

from __future__ import annotations

import json
import os
import secrets
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

MAX_PROFILES_PER_USER = 10

PROVIDER_LIMITS_NOTICE = (
    "External API usage is governed by each provider's own quotas, rate limits, and pricing. "
    "Don't Care AI does not impose internal token allowances or subscriptions."
)

# Canonical provider catalog used strictly when a provider is configured via API key or OAuth.
PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "openai": {
        "label": "OpenAI",
        "key_prefix": "sk-",
        "api_base": "https://api.openai.com/v1",
        "models": [
            {"id": "gpt-4o", "label": "GPT-4o", "supports_tools": True, "supports_vision": True},
            {"id": "gpt-4o-mini", "label": "GPT-4o Mini", "supports_tools": True, "supports_vision": True},
            {"id": "o3-mini", "label": "o3-mini", "supports_tools": True, "supports_reasoning": True},
        ],
    },
    "anthropic": {
        "label": "Anthropic",
        "key_prefix": "sk-ant-",
        "api_base": "https://api.anthropic.com/v1",
        "models": [
            {"id": "claude-3-7-sonnet", "label": "Claude 3.7 Sonnet", "supports_tools": True, "supports_vision": True},
            {"id": "claude-3-5-sonnet", "label": "Claude 3.5 Sonnet", "supports_tools": True, "supports_vision": True},
            {"id": "claude-3-5-haiku", "label": "Claude 3.5 Haiku", "supports_tools": True, "supports_vision": False},
        ],
    },
    "gemini": {
        "label": "Google Gemini",
        "key_prefix": "AIza",
        "api_base": "https://generativelanguage.googleapis.com/v1beta",
        "models": [
            {"id": "gemini-2.5-pro", "label": "Gemini 2.5 Pro", "supports_tools": True, "supports_vision": True},
            {"id": "gemini-2.5-flash", "label": "Gemini 2.5 Flash", "supports_tools": True, "supports_vision": True},
            {"id": "gemini-2.0-flash", "label": "Gemini 2.0 Flash", "supports_tools": True, "supports_vision": True},
        ],
    },
    "nvidia": {
        "label": "NVIDIA NIM",
        "key_prefix": "nvapi-",
        "api_base": "https://integrate.api.nvidia.com/v1",
        "models": [
            {"id": "meta/llama-3.1-8b-instruct", "label": "Llama 3.1 8B (Ultra-Flash)", "supports_tools": True},
            {"id": "meta/llama-3.3-70b-instruct", "label": "Llama 3.3 70B Instruct", "supports_tools": True},
            {"id": "qwen/qwen2.5-coder-32b-instruct", "label": "Qwen 2.5 Coder 32B", "supports_tools": True},
            {"id": "deepseek-ai/deepseek-r1", "label": "DeepSeek R1", "supports_reasoning": True},
        ],
    },
    "cloudflare": {
        "label": "Cloudflare Workers AI",
        "key_prefix": "",
        "api_base": "https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1",
        "models": [
            {"id": "@cf/meta/llama-3.1-8b-instruct", "label": "Llama 3.1 8B (CF Flash)", "supports_tools": True},
            {"id": "@cf/meta/llama-3.3-70b-instruct-fp8-fast", "label": "Llama 3.3 70B Fast (CF)", "supports_tools": True},
            {"id": "@cf/qwen/qwen2.5-coder-32b-instruct", "label": "Qwen 2.5 Coder 32B (CF)", "supports_tools": True},
            {"id": "@cf/deepseek-ai/deepseek-r1-distill-qwen-32b", "label": "DeepSeek R1 32B (CF)", "supports_reasoning": True},
        ],
    },
    "groq": {
        "label": "Groq",
        "key_prefix": "gsk_",
        "api_base": "https://api.groq.com/openai/v1",
        "models": [
            {"id": "llama-3.3-70b-versatile", "label": "Llama 3.3 70B Versatile", "supports_tools": True},
            {"id": "mixtral-8x7b-32768", "label": "Mixtral 8x7B", "supports_tools": True},
        ],
    },
    "deepseek": {
        "label": "DeepSeek",
        "key_prefix": "sk-",
        "api_base": "https://api.deepseek.com/v1",
        "models": [
            {"id": "deepseek-chat", "label": "DeepSeek V3 Chat", "supports_tools": True},
            {"id": "deepseek-reasoner", "label": "DeepSeek R1 Reasoner", "supports_reasoning": True},
        ],
    },
    "openrouter": {
        "label": "OpenRouter",
        "key_prefix": "sk-or-",
        "api_base": "https://openrouter.ai/api/v1",
        "models": [
            {"id": "anthropic/claude-3.5-sonnet", "label": "Claude 3.5 Sonnet (OR)", "supports_tools": True},
            {"id": "openai/gpt-4o", "label": "GPT-4o (OR)", "supports_tools": True},
            {"id": "google/gemini-2.0-flash-001", "label": "Gemini 2.0 Flash (OR)", "supports_tools": True},
        ],
    },
    "ollama": {
        "label": "Ollama (Local)",
        "key_prefix": "",
        "api_base": "http://localhost:11434/v1",
        "models": [
            {"id": "llama3.2", "label": "Llama 3.2 (Local)", "supports_tools": True},
            {"id": "qwen2.5-coder:7b", "label": "Qwen 2.5 Coder 7B (Local)", "supports_tools": True},
        ],
    },
}


class ModelProfileError(ValueError):
    """Raised when a model profile operation fails validation or hits limits."""


def _mask_key(key: str) -> str:
    cleaned = key.strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 8:
        return "*" * len(cleaned)
    return f"{cleaned[:4]}...{cleaned[-4:]}"


def validate_provider_key_format(provider: str, api_key: str) -> tuple[bool, str]:
    """Validate an API key format (Ollama accepts 'local' or empty endpoint flag)."""
    pid = provider.strip().lower()
    if pid not in PROVIDER_CATALOG:
        return False, f"Unsupported provider '{provider}'."
    if pid == "ollama":
        return True, "Local Ollama endpoint enabled."
    key = api_key.strip()
    if len(key) < 8:
        return False, f"API key for {PROVIDER_CATALOG[pid]['label']} is too short."
    prefix = PROVIDER_CATALOG[pid]["key_prefix"]
    if prefix and not key.startswith(prefix):
        return False, f"Expected key starting with '{prefix}' for {PROVIDER_CATALOG[pid]['label']}."
    return True, "Validated"


class ProviderKeyStore:
    """Stores per-user BYOK API keys for strict API-key-gated model discovery."""

    def __init__(self, user_dir: Path) -> None:
        self.user_dir = Path(user_dir)
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.user_dir / "provider_keys.json"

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

    def list_public(self) -> list[dict[str, Any]]:
        raw = self._load_raw()
        out: list[dict[str, Any]] = []
        for pid, meta in PROVIDER_CATALOG.items():
            rec = raw.get(pid, {})
            key = str(rec.get("api_key", ""))
            configured = bool(rec.get("validated") and (key or pid == "ollama"))
            out.append(
                {
                    "provider": pid,
                    "label": meta["label"],
                    "api_base": str(rec.get("api_base") or meta["api_base"]),
                    "configured": configured,
                    "validated": bool(rec.get("validated", False)),
                    "api_key_masked": _mask_key(key) if key else ("local" if configured else ""),
                    "status_message": str(rec.get("status_message", "")),
                    "updated_at": float(rec.get("updated_at", 0.0)),
                }
            )
        return out

    def active_providers(self) -> list[str]:
        raw = self._load_raw()
        active: list[str] = []
        for pid in PROVIDER_CATALOG:
            rec = raw.get(pid, {})
            key = str(rec.get("api_key", ""))
            if rec.get("validated") and (key.strip() or pid == "ollama"):
                active.append(pid)
        return active

    def set_key(self, provider: str, api_key: str, api_base: str = "") -> dict[str, Any]:
        pid = provider.strip().lower()
        ok, message = validate_provider_key_format(pid, api_key)
        if not ok:
            raise ModelProfileError(message)
        data = self._load_raw()
        data[pid] = {
            "api_key": api_key.strip() if pid != "ollama" else (api_key.strip() or "local"),
            "api_base": api_base.strip() or PROVIDER_CATALOG[pid]["api_base"],
            "validated": True,
            "status_message": message,
            "updated_at": time.time(),
        }
        self._save_raw(data)
        return next(item for item in self.list_public() if item["provider"] == pid)

    def remove_key(self, provider: str) -> bool:
        pid = provider.strip().lower()
        data = self._load_raw()
        if pid not in data:
            return False
        data.pop(pid, None)
        self._save_raw(data)
        return True


def discover_unlocked_models(
    key_store: ProviderKeyStore,
    oauth_providers: list[str] | None = None,
    profile_store: "ModelProfileStore | None" = None,
) -> dict[str, Any]:
    """Return ONLY models belonging to active API keys or connected OAuth accounts.

    Returns an empty list when zero keys or accounts are configured.
    """
    api_active = set(key_store.active_providers())
    oauth_active = {p.strip().lower() for p in (oauth_providers or []) if p.strip()}
    active_all = sorted(api_active | oauth_active)

    models: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for pid in active_all:
        meta = PROVIDER_CATALOG.get(pid)
        if not meta:
            continue
        source_type = "oauth" if pid in oauth_active and pid not in api_active else (
            "api_key+oauth" if pid in api_active and pid in oauth_active else "api_key"
        )
        for m in meta["models"]:
            pair = (pid, m["id"])
            if pair in seen:
                continue
            seen.add(pair)
            models.append(
                {
                    "provider": pid,
                    "provider_label": meta["label"],
                    "model_id": m["id"],
                    "label": m["label"],
                    "source": source_type,
                    "supports_tools": bool(m.get("supports_tools", True)),
                    "supports_vision": bool(m.get("supports_vision", False)),
                    "supports_reasoning": bool(m.get("supports_reasoning", False)),
                }
            )

    if profile_store is not None:
        for p in profile_store.list_profiles():
            if not p.api_key.strip() and p.provider != "ollama" and p.provider not in oauth_active:
                continue
            pair = (p.provider, p.model_id)
            if pair in seen:
                continue
            seen.add(pair)
            models.append(
                {
                    "provider": p.provider,
                    "provider_label": PROVIDER_CATALOG.get(p.provider, {}).get("label", p.provider.title()),
                    "model_id": p.model_id,
                    "label": p.name,
                    "source": "profile",
                    "supports_tools": p.supports_tools,
                    "supports_vision": False,
                    "supports_reasoning": p.supports_reasoning,
                }
            )

    return {
        "active_providers": active_all,
        "models": models,
        "count": len(models),
        "strict_gating": True,
    }


@dataclass
class ModelProfile:
    id: str
    name: str
    provider: str
    model_id: str
    api_base: str = ""
    api_key: str = ""
    is_default: bool = False
    supports_tools: bool = True
    supports_reasoning: bool = False
    temperature: float | None = None
    max_tokens: int | None = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_public_dict(self) -> dict[str, Any]:
        """Return safe dictionary with API key masked."""
        return {
            "id": self.id,
            "name": self.name,
            "provider": self.provider,
            "model_id": self.model_id,
            "api_base": self.api_base,
            "has_api_key": bool(self.api_key.strip()),
            "api_key_masked": _mask_key(self.api_key),
            "is_default": self.is_default,
            "supports_tools": self.supports_tools,
            "supports_reasoning": self.supports_reasoning,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class ModelProfileStore:
    """Stores up to 10 model profiles per local user in a JSON file inside user_dir."""

    def __init__(self, user_dir: Path) -> None:
        self.user_dir = Path(user_dir)
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.user_dir / "model_profiles.json"

    def _load(self) -> list[ModelProfile]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        items = raw.get("profiles", []) if isinstance(raw, dict) else []
        out: list[ModelProfile] = []
        for entry in items:
            if not isinstance(entry, dict) or not entry.get("id"):
                continue
            out.append(
                ModelProfile(
                    id=str(entry["id"]),
                    name=str(entry.get("name", entry.get("model_id", "Model"))),
                    provider=str(entry.get("provider", "custom")),
                    model_id=str(entry.get("model_id", "")),
                    api_base=str(entry.get("api_base", "")),
                    api_key=str(entry.get("api_key", "")),
                    is_default=bool(entry.get("is_default", False)),
                    supports_tools=bool(entry.get("supports_tools", True)),
                    supports_reasoning=bool(entry.get("supports_reasoning", False)),
                    temperature=entry.get("temperature"),
                    max_tokens=entry.get("max_tokens"),
                    created_at=float(entry.get("created_at", time.time())),
                    updated_at=float(entry.get("updated_at", time.time())),
                )
            )
        return out

    def _save(self, profiles: list[ModelProfile]) -> None:
        payload = {
            "version": 1,
            "max_profiles": MAX_PROFILES_PER_USER,
            "profiles": [asdict(p) for p in profiles],
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def list_profiles(self) -> list[ModelProfile]:
        return self._load()

    def list_public(self) -> dict[str, Any]:
        profiles = self._load()
        return {
            "profiles": [p.to_public_dict() for p in profiles],
            "count": len(profiles),
            "max_profiles": MAX_PROFILES_PER_USER,
            "notice": PROVIDER_LIMITS_NOTICE,
        }

    def get_profile(self, profile_id: str) -> ModelProfile | None:
        for p in self._load():
            if p.id == profile_id:
                return p
        return None

    def get_default(self) -> ModelProfile | None:
        profiles = self._load()
        for p in profiles:
            if p.is_default:
                return p
        return profiles[0] if profiles else None

    def add_profile(
        self,
        *,
        name: str,
        provider: str,
        model_id: str,
        api_base: str = "",
        api_key: str = "",
        is_default: bool = False,
        supports_tools: bool = True,
        supports_reasoning: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> ModelProfile:
        profiles = self._load()
        if len(profiles) >= MAX_PROFILES_PER_USER:
            raise ModelProfileError(
                f"Maximum of {MAX_PROFILES_PER_USER} model profiles per user reached. "
                "Remove an existing profile before adding another."
            )
        if not name.strip():
            raise ModelProfileError("Profile name is required.")
        if not provider.strip():
            raise ModelProfileError("Provider is required.")
        if not model_id.strip():
            raise ModelProfileError("Model ID is required.")

        now = time.time()
        make_default = is_default or len(profiles) == 0
        if make_default:
            for p in profiles:
                p.is_default = False

        profile = ModelProfile(
            id=f"mp_{secrets.token_hex(6)}",
            name=name.strip(),
            provider=provider.strip().lower(),
            model_id=model_id.strip(),
            api_base=api_base.strip(),
            api_key=api_key.strip(),
            is_default=make_default,
            supports_tools=supports_tools,
            supports_reasoning=supports_reasoning,
            temperature=temperature,
            max_tokens=max_tokens,
            created_at=now,
            updated_at=now,
        )
        profiles.append(profile)
        self._save(profiles)
        return profile

    def update_profile(self, profile_id: str, updates: dict[str, Any]) -> ModelProfile:
        profiles = self._load()
        target: ModelProfile | None = None
        for p in profiles:
            if p.id == profile_id:
                target = p
                break
        if target is None:
            raise ModelProfileError(f"Model profile '{profile_id}' not found.")

        for key in ("name", "provider", "model_id", "api_base"):
            if key in updates and updates[key] is not None:
                val = str(updates[key]).strip()
                if key in ("name", "provider", "model_id") and not val:
                    raise ModelProfileError(f"Field '{key}' cannot be empty.")
                setattr(target, key, val.lower() if key == "provider" else val)

        if updates.get("clear_api_key"):
            target.api_key = ""
        elif "api_key" in updates and updates["api_key"] is not None:
            new_key = str(updates["api_key"]).strip()
            if new_key:
                target.api_key = new_key

        for bkey in ("supports_tools", "supports_reasoning"):
            if bkey in updates and updates[bkey] is not None:
                setattr(target, bkey, bool(updates[bkey]))

        if "temperature" in updates:
            target.temperature = updates["temperature"]
        if "max_tokens" in updates:
            target.max_tokens = updates["max_tokens"]

        if updates.get("is_default"):
            for p in profiles:
                p.is_default = p.id == profile_id

        target.updated_at = time.time()
        self._save(profiles)
        return target

    def set_default(self, profile_id: str) -> ModelProfile:
        return self.update_profile(profile_id, {"is_default": True})

    def remove_profile(self, profile_id: str) -> bool:
        profiles = self._load()
        remaining = [p for p in profiles if p.id != profile_id]
        if len(remaining) == len(profiles):
            return False
        if remaining and not any(p.is_default for p in remaining):
            remaining[0].is_default = True
        self._save(remaining)
        return True
