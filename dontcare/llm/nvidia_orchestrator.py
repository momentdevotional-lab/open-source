"""NVIDIA NIM API Orchestration engine for DON'T CARE (Ultra-Flash mode).

Supports OpenAI-compatible NVIDIA NIM endpoints (``https://integrate.api.nvidia.com/v1``)
with:
- Active free-tier NVIDIA-hosted models ordered for ultra-low latency first.
- Instant failover on 404/408/422/429/5xx without slow 45s+ stalls.
- Immediate stop on 401/403 (bad key) with clear error details.
- Browser-safe User-Agent header so edge WAFs don't reject urllib calls.
- Live ``probe_nvidia_key()`` check against ``GET /models``.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

NVIDIA_DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
NVIDIA_USER_AGENT = "DontCareAI/2.0 (OpenAI-Compatible; +https://build.nvidia.com)"

NVIDIA_MODEL_CATALOG: list[dict[str, Any]] = [
    {
        "id": "meta/llama-3.1-8b-instruct",
        "label": "Llama 3.1 8B Instruct (Ultra-Flash)",
        "recommended_roles": ["chat_control", "automation", "terminal_control"],
        "supports_tools": True,
        "supports_reasoning": False,
        "context_window": 131072,
    },
    {
        "id": "meta/llama-3.3-70b-instruct",
        "label": "Llama 3.3 70B Instruct",
        "recommended_roles": ["chat_control", "research", "automation"],
        "supports_tools": True,
        "supports_reasoning": False,
        "context_window": 131072,
    },
    {
        "id": "qwen/qwen2.5-coder-32b-instruct",
        "label": "Qwen 2.5 Coder 32B Instruct",
        "recommended_roles": ["coding", "terminal_control"],
        "supports_tools": True,
        "supports_reasoning": False,
        "context_window": 32768,
    },
    {
        "id": "mistralai/mistral-7b-instruct-v0.3",
        "label": "Mistral 7B Instruct v0.3 (Fast)",
        "recommended_roles": ["chat_control", "automation"],
        "supports_tools": True,
        "supports_reasoning": False,
        "context_window": 32768,
    },
    {
        "id": "deepseek-ai/deepseek-r1",
        "label": "DeepSeek R1 (Reasoning)",
        "recommended_roles": ["research", "coding"],
        "supports_tools": False,
        "supports_reasoning": True,
        "context_window": 65536,
    },
    {
        "id": "qwen/qwen2.5-72b-instruct",
        "label": "Qwen 2.5 72B Instruct",
        "recommended_roles": ["chat_control", "automation", "research"],
        "supports_tools": True,
        "supports_reasoning": False,
        "context_window": 131072,
    },
]

DEFAULT_ROLE_ROUTES: dict[str, list[str]] = {
    "chat_control": [
        "meta/llama-3.1-8b-instruct",
        "meta/llama-3.3-70b-instruct",
        "mistralai/mistral-7b-instruct-v0.3",
    ],
    "terminal_control": [
        "qwen/qwen2.5-coder-32b-instruct",
        "meta/llama-3.1-8b-instruct",
        "meta/llama-3.3-70b-instruct",
    ],
    "coding": [
        "qwen/qwen2.5-coder-32b-instruct",
        "meta/llama-3.3-70b-instruct",
        "deepseek-ai/deepseek-r1",
    ],
    "research": [
        "meta/llama-3.3-70b-instruct",
        "deepseek-ai/deepseek-r1",
        "qwen/qwen2.5-72b-instruct",
    ],
    "automation": [
        "meta/llama-3.1-8b-instruct",
        "mistralai/mistral-7b-instruct-v0.3",
        "meta/llama-3.3-70b-instruct",
    ],
}

RETRYABLE_HTTP_CODES = {408, 429, 500, 502, 503, 504}
AUTH_FAIL_CODES = {401, 403}


class NvidiaOrchestrationError(RuntimeError):
    """Raised when NVIDIA NIM authentication or all candidate models fail."""

    def __init__(self, message: str, attempts: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.attempts = attempts


@dataclass
class NvidiaOrchestrationResult:
    model_used: str
    role: str
    content: str
    raw_response: dict[str, Any]
    attempts: list[dict[str, Any]] = field(default_factory=list)
    latency_ms: float = 0.0


@dataclass
class NvidiaConfig:
    api_key: str = ""
    base_url: str = NVIDIA_DEFAULT_BASE_URL
    timeout_seconds: float = 12.0
    max_retries_per_model: int = 0
    ultra_flash: bool = True
    role_routes: dict[str, list[str]] = field(
        default_factory=lambda: {k: list(v) for k, v in DEFAULT_ROLE_ROUTES.items()}
    )


TransportFn = Callable[[str, dict[str, str], dict[str, Any], float], tuple[int, dict[str, Any]]]


def _default_transport(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout: float,
) -> tuple[int, dict[str, Any]]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return resp.getcode(), body
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {"error": raw}
        return exc.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return 0, {"error": str(exc)}


def probe_nvidia_key(
    api_key: str,
    base_url: str = NVIDIA_DEFAULT_BASE_URL,
    timeout: float = 6.0,
) -> dict[str, Any]:
    """Quick live verification of an NVIDIA NIM API key via ``GET /models``."""
    key = api_key.strip()
    if not key:
        return {"ok": False, "status": 0, "error": "NVIDIA API key is empty."}
    url = f"{base_url.rstrip('/')}/models"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "application/json",
            "User-Agent": NVIDIA_USER_AGENT,
        },
        method="GET",
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            models = [m.get("id") for m in (data.get("data") or []) if isinstance(m, dict) and m.get("id")]
            return {
                "ok": True,
                "status": resp.getcode(),
                "latency_ms": round((time.monotonic() - started) * 1000.0, 2),
                "model_count": len(models),
                "sample_models": models[:8],
            }
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")[:240]
        return {
            "ok": False,
            "status": exc.code,
            "latency_ms": round((time.monotonic() - started) * 1000.0, 2),
            "error": raw or f"HTTP {exc.code}",
        }
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {
            "ok": False,
            "status": 0,
            "latency_ms": round((time.monotonic() - started) * 1000.0, 2),
            "error": str(exc),
        }


class NvidiaOrchestrator:
    """Routes requests across NVIDIA NIM models with ultra-flash failover."""

    def __init__(
        self,
        config: NvidiaConfig | None = None,
        *,
        transport: TransportFn | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config or NvidiaConfig()
        self._transport = transport or _default_transport
        self._sleep = sleep_fn

    def get_route(self, role: str) -> list[str]:
        if role in self.config.role_routes and self.config.role_routes[role]:
            return list(self.config.role_routes[role])
        return list(DEFAULT_ROLE_ROUTES.get(role, DEFAULT_ROLE_ROUTES["chat_control"]))

    def set_route(self, role: str, model_ids: list[str]) -> list[str]:
        cleaned = [m.strip() for m in model_ids if m and m.strip()]
        if not cleaned:
            raise ValueError("Route must contain at least one NVIDIA model ID.")
        self.config.role_routes[role] = cleaned
        return cleaned

    def chat_completion(
        self,
        *,
        role: str,
        messages: list[dict[str, Any]],
        temperature: float = 0.2,
        max_tokens: int = 1024,
        tools: list[dict[str, Any]] | None = None,
    ) -> NvidiaOrchestrationResult:
        api_key = self.config.api_key.strip()
        if not api_key:
            raise NvidiaOrchestrationError(
                "NVIDIA API key is not configured. Add your NVIDIA API key in Model Settings.",
                attempts=[],
            )

        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": NVIDIA_USER_AGENT,
        }

        candidates = self.get_route(role)
        attempts: list[dict[str, Any]] = []
        started = time.monotonic()

        for model_id in candidates:
            payload: dict[str, Any] = {
                "model": model_id,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            }
            if tools and "deepseek-r1" not in model_id:
                payload["tools"] = tools

            max_retries = 0 if self.config.ultra_flash else self.config.max_retries_per_model
            for retry in range(max_retries + 1):
                status, body = self._transport(url, headers, payload, self.config.timeout_seconds)
                if 200 <= status < 300:
                    choices = body.get("choices") or []
                    content = ""
                    if choices and isinstance(choices[0], dict):
                        msg = choices[0].get("message") or {}
                        content = str(msg.get("content") or "")
                    elapsed = (time.monotonic() - started) * 1000.0
                    attempts.append({"model": model_id, "status": status, "retry": retry, "ok": True})
                    return NvidiaOrchestrationResult(
                        model_used=model_id,
                        role=role,
                        content=content,
                        raw_response=body,
                        attempts=attempts,
                        latency_ms=round(elapsed, 2),
                    )

                err_msg = body.get("error", body) if isinstance(body, dict) else str(body)
                attempts.append(
                    {
                        "model": model_id,
                        "status": status,
                        "retry": retry,
                        "ok": False,
                        "error": str(err_msg)[:240],
                    }
                )
                if status in AUTH_FAIL_CODES:
                    raise NvidiaOrchestrationError(
                        f"NVIDIA API key rejected (HTTP {status}). Check that your key starts with 'nvapi-' and is active on build.nvidia.com.",
                        attempts=attempts,
                    )
                is_retryable = status == 0 or status in RETRYABLE_HTTP_CODES
                if is_retryable and retry < max_retries:
                    self._sleep(min(0.15 * (2**retry), 0.25))
                    continue
                break

        raise NvidiaOrchestrationError(
            f"All NVIDIA orchestration candidates failed for role '{role}'.",
            attempts=attempts,
        )

    def status_summary(self) -> dict[str, Any]:
        key = self.config.api_key.strip()
        masked = f"{key[:4]}...{key[-4:]}" if len(key) > 8 else ("*" * len(key) if key else "")
        return {
            "configured": bool(key),
            "api_key_masked": masked,
            "base_url": self.config.base_url,
            "ultra_flash": self.config.ultra_flash,
            "timeout_seconds": self.config.timeout_seconds,
            "catalog": NVIDIA_MODEL_CATALOG,
            "role_routes": {k: list(v) for k, v in self.config.role_routes.items()},
            "notice": (
                "NVIDIA NIM calls use your own NVIDIA API key (free developer credits on build.nvidia.com). "
                "Ultra-Flash mode uses fast 12s failover and skips retries on 401/403."
            ),
        }
