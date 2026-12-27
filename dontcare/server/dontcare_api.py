"""Don't Care AI FastAPI router:
- Local scrypt auth (unchanged)
- Strict API-key-gated model discovery & BYOK key validation
- Unified OAuth / session-token bridges for ChatGPT, Claude & Gemini
- 5-slot workflow model assignment + multi-step WorkflowManager
- Zero-lag async WebSocket/SSE live Linux screen & cursor streaming
- Non-blocking NVIDIA API orchestration
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..agent.roles import AgentRoleError, AgentRoleStore
from ..agent.workflow_manager import WorkflowManager
from ..auth.local_auth import (
    LOCAL_IDENTIFIER_NOTICE,
    AccountLockedError,
    AuthError,
    LocalAccountStore,
)
from ..computer.live_stream import LiveScreenStreamer, format_sse
from ..llm.model_profiles import (
    MAX_PROFILES_PER_USER,
    PROVIDER_LIMITS_NOTICE,
    ModelProfileError,
    ModelProfileStore,
    ProviderKeyStore,
    discover_unlocked_models,
)
from ..llm.nvidia_orchestrator import (
    NVIDIA_DEFAULT_BASE_URL,
    probe_nvidia_key,
    NVIDIA_MODEL_CATALOG,
    NvidiaConfig,
    NvidiaOrchestrationError,
    NvidiaOrchestrator,
)
from ..oauth.manager import OAuthAccountManager, OAuthError
from ..cloud_storage.google_drive import GoogleDriveError, GoogleDriveStore


class RegisterBody(BaseModel):
    email: str
    password: str
    display_name: str | None = None


class LoginBody(BaseModel):
    email: str
    password: str


class ChangePasswordBody(BaseModel):
    current_password: str
    new_password: str


class DeleteAccountBody(BaseModel):
    password: str


class ModelProfileCreateBody(BaseModel):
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


class ModelProfileUpdateBody(BaseModel):
    name: str | None = None
    provider: str | None = None
    model_id: str | None = None
    api_base: str | None = None
    api_key: str | None = None
    clear_api_key: bool = False
    is_default: bool | None = None
    supports_tools: bool | None = None
    supports_reasoning: bool | None = None
    temperature: float | None = None
    max_tokens: int | None = None


class ProviderKeyBody(BaseModel):
    api_key: str = ""
    api_base: str = ""


class OAuthLoginBody(BaseModel):
    redirect_uri: str = "http://localhost:1455/oauth/callback"


class OAuthCallbackBody(BaseModel):
    code: str
    state: str = ""
    account_label: str = ""


class OAuthSessionBody(BaseModel):
    session_token: str
    account_label: str = ""


class AgentRoleUpdateBody(BaseModel):
    model_profile_id: str | None = None
    assigned_provider: str | None = None
    assigned_model_id: str | None = None
    system_instructions: str | None = None
    enabled: bool | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)


class WorkflowPlanBody(BaseModel):
    prompt: str


class ScreenConfigBody(BaseModel):
    fps: int | None = Field(default=None, ge=1, le=20)
    jpeg_quality: int | None = Field(default=None, ge=30, le=95)
    max_width: int | None = Field(default=None, ge=480, le=1920)
    speed_preset: str | None = None
    require_approval_for_clicks: bool | None = None
    require_approval_for_shell: bool | None = None


class CursorTelemetryBody(BaseModel):
    x: float | None = None
    y: float | None = None
    click_button: str | None = None
    action_step: str | None = None
    window_title: str | None = None
    app_name: str | None = None




class GDriveCredentialsBody(BaseModel):
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = "http://localhost"
    credentials_json: str | dict[str, Any] | None = None


class GDriveStartBody(BaseModel):
    redirect_uri: str | None = None


class GDriveExchangeBody(BaseModel):
    code: str
    state: str = ""
    redirect_uri: str | None = None


class GDriveSettingsBody(BaseModel):
    auto_clean_local: bool


class GDriveOffloadBody(BaseModel):
    local_path: str


class GDriveDownloadBody(BaseModel):
    file_id: str
    filename: str

class NvidiaKeyBody(BaseModel):
    api_key: str
    base_url: str = NVIDIA_DEFAULT_BASE_URL


class NvidiaRouteBody(BaseModel):
    model_ids: list[str]


class NvidiaOrchestrateBody(BaseModel):
    role: str = "chat"
    messages: list[dict[str, Any]]
    temperature: float = 0.2
    max_tokens: int = 1024


def _load_nvidia_store(user_dir: Path) -> NvidiaConfig:
    path = user_dir / "nvidia_config.json"
    if not path.exists():
        return NvidiaConfig()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return NvidiaConfig()
    cfg = NvidiaConfig(
        api_key=str(raw.get("api_key", "")),
        base_url=str(raw.get("base_url", NVIDIA_DEFAULT_BASE_URL)),
    )
    routes = raw.get("role_routes")
    if isinstance(routes, dict):
        for role, models in routes.items():
            if isinstance(models, list) and models:
                cfg.role_routes[str(role)] = [str(m) for m in models]
    return cfg


def _save_nvidia_store(user_dir: Path, cfg: NvidiaConfig) -> None:
    path = user_dir / "nvidia_config.json"
    payload = {
        "api_key": cfg.api_key,
        "base_url": cfg.base_url,
        "role_routes": cfg.role_routes,
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    tmp.replace(path)


def create_dontcare_router(data_dir: Path) -> APIRouter:
    """Create the Don't Care AI independent API router bound to ``data_dir``."""
    router = APIRouter(prefix="/api")
    auth_store = LocalAccountStore(Path(data_dir) / "dontcare_local")
    streamer = LiveScreenStreamer()

    def _extract_token(authorization: str | None, request: Request) -> str | None:
        if authorization and authorization.lower().startswith("bearer "):
            return authorization[7:].strip()
        cookie = request.cookies.get("dc_session")
        if cookie:
            return cookie.strip()
        return None

    def _require_user(authorization: str | None, request: Request):  # noqa: ANN202
        token = _extract_token(authorization, request)
        user = auth_store.resolve_session(token)
        if user is None:
            raise HTTPException(status_code=401, detail="Local authentication required.")
        return user

    def _unlocked_payload(user_data_dir: Path) -> dict[str, Any]:
        keys = ProviderKeyStore(user_data_dir / "models")
        oauth = OAuthAccountManager(user_data_dir / "oauth")
        profiles = ModelProfileStore(user_data_dir / "models")
        return discover_unlocked_models(keys, oauth.active_providers(), profiles)

    # ── Independent Local Account System ────────────────────────────────────
    @router.get("/local-auth/status")
    async def local_auth_status() -> dict[str, Any]:
        return {
            "app_name": "Don't Care AI",
            "local_only": True,
            "sync_enabled": False,
            "email_verification": False,
            "has_accounts": auth_store.has_accounts(),
            "notice": LOCAL_IDENTIFIER_NOTICE,
            "allowances_enabled": False,
            "subscriptions_enabled": False,
            "max_model_profiles": MAX_PROFILES_PER_USER,
        }

    @router.post("/local-auth/register")
    async def local_register(body: RegisterBody) -> dict[str, Any]:
        try:
            session = auth_store.register(body.email, body.password, body.display_name)
        except AuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {
            "token": session.token,
            "expires_at": session.expires_at,
            "user": session.user.to_public_dict(),
        }

    @router.post("/local-auth/login")
    async def local_login(body: LoginBody) -> dict[str, Any]:
        try:
            session = auth_store.login(body.email, body.password)
        except AccountLockedError as exc:
            raise HTTPException(
                status_code=429,
                detail=str(exc),
                headers={"Retry-After": str(int(exc.retry_after_seconds) + 1)},
            ) from exc
        except AuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        return {
            "token": session.token,
            "expires_at": session.expires_at,
            "user": session.user.to_public_dict(),
        }

    @router.post("/local-auth/logout")
    async def local_logout(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        token = _extract_token(authorization, request)
        auth_store.logout(token)
        return {"ok": True}

    @router.get("/local-auth/me")
    async def local_me(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        return user.to_public_dict()

    @router.post("/local-auth/change-password")
    async def local_change_password(
        body: ChangePasswordBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        try:
            auth_store.change_password(user.user_id, body.current_password, body.new_password)
        except AuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True}

    @router.delete("/local-auth/account")
    async def local_delete_account(
        body: DeleteAccountBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        try:
            auth_store.delete_account(user.user_id, body.password)
        except AuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True, "deleted": True}

    # ── Strict API-Key-Gated Model Discovery ────────────────────────────────
    @router.get("/keys")
    async def list_provider_keys(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        keys = ProviderKeyStore(user.data_dir / "models").list_public()
        return {"keys": keys, "notice": PROVIDER_LIMITS_NOTICE}

    @router.put("/keys/{provider}")
    async def save_provider_key(
        provider: str,
        body: ProviderKeyBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = ProviderKeyStore(user.data_dir / "models")
        try:
            entry = await asyncio.to_thread(store.set_key, provider, body.api_key, body.api_base)
        except ModelProfileError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"key": entry, "unlocked": _unlocked_payload(user.data_dir)}

    @router.delete("/keys/{provider}")
    async def delete_provider_key(
        provider: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = ProviderKeyStore(user.data_dir / "models")
        removed = store.remove_key(provider)
        oauth = OAuthAccountManager(user.data_dir / "oauth")
        if provider.lower() not in oauth.active_providers():
            AgentRoleStore(user.data_dir / "agents").clear_provider_assignments(provider)
        return {"ok": removed, "unlocked": _unlocked_payload(user.data_dir)}

    @router.get("/models/unlocked")
    async def get_unlocked_models(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        return _unlocked_payload(user.data_dir)

    # ── Web OAuth / Session Login (ChatGPT, Claude, Gemini) ─────────────────
    @router.get("/oauth/accounts")
    async def list_oauth_accounts(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        mgr = OAuthAccountManager(user.data_dir / "oauth")
        return {"accounts": mgr.list_status()}

    @router.post("/oauth/{provider}/login")
    async def start_oauth_login(
        provider: str,
        body: OAuthLoginBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        mgr = OAuthAccountManager(user.data_dir / "oauth")
        try:
            return mgr.start_pkce_login(provider, body.redirect_uri)
        except OAuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/oauth/{provider}/callback")
    async def complete_oauth_callback(
        provider: str,
        body: OAuthCallbackBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        mgr = OAuthAccountManager(user.data_dir / "oauth")
        try:
            account = mgr.complete_callback(
                provider, code=body.code, state=body.state, account_label=body.account_label
            )
        except OAuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"account": account, "unlocked": _unlocked_payload(user.data_dir)}

    @router.post("/oauth/{provider}/session")
    async def connect_oauth_session(
        provider: str,
        body: OAuthSessionBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        mgr = OAuthAccountManager(user.data_dir / "oauth")
        try:
            account = mgr.connect_session_token(
                provider, session_token=body.session_token, account_label=body.account_label
            )
        except OAuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"account": account, "unlocked": _unlocked_payload(user.data_dir)}

    @router.post("/oauth/{provider}/disconnect")
    async def disconnect_oauth_account(
        provider: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        mgr = OAuthAccountManager(user.data_dir / "oauth")
        try:
            account = mgr.disconnect(provider)
        except OAuthError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        keys = ProviderKeyStore(user.data_dir / "models")
        if provider.lower() not in keys.active_providers():
            AgentRoleStore(user.data_dir / "agents").clear_provider_assignments(provider)
        return {"account": account, "unlocked": _unlocked_payload(user.data_dir)}

    # ── Model Profiles (Up to 10 per user) ──────────────────────────────────
    @router.get("/models/profiles")
    async def list_model_profiles(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        return ModelProfileStore(user.data_dir / "models").list_public()

    @router.post("/models/profiles")
    async def create_model_profile(
        body: ModelProfileCreateBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = ModelProfileStore(user.data_dir / "models")
        try:
            profile = store.add_profile(**body.model_dump())
        except ModelProfileError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"profile": profile.to_public_dict(), "notice": PROVIDER_LIMITS_NOTICE}

    @router.put("/models/profiles/{profile_id}")
    async def update_model_profile(
        profile_id: str,
        body: ModelProfileUpdateBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = ModelProfileStore(user.data_dir / "models")
        updates = {k: v for k, v in body.model_dump().items() if v is not None}
        try:
            profile = store.update_profile(profile_id, updates)
        except ModelProfileError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"profile": profile.to_public_dict()}

    @router.post("/models/profiles/{profile_id}/default")
    async def set_default_model_profile(
        profile_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = ModelProfileStore(user.data_dir / "models")
        try:
            profile = store.set_default(profile_id)
        except ModelProfileError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"profile": profile.to_public_dict()}

    @router.delete("/models/profiles/{profile_id}")
    async def delete_model_profile(
        profile_id: str,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = ModelProfileStore(user.data_dir / "models")
        if not store.remove_profile(profile_id):
            raise HTTPException(status_code=404, detail="Model profile not found.")
        return {"ok": True}

    # ── Five Specialized Workflow Slots & Intelligent Router ────────────────
    @router.get("/agents/roles")
    async def list_agent_roles(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        roles = AgentRoleStore(user.data_dir / "agents").list_roles()
        return {"roles": [r.to_dict() for r in roles], "count": len(roles)}

    @router.put("/agents/roles/{role_id}")
    async def update_agent_role(
        role_id: str,
        body: AgentRoleUpdateBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        if body.model_profile_id:
            mp = ModelProfileStore(user.data_dir / "models").get_profile(body.model_profile_id)
            if mp is None:
                raise HTTPException(
                    status_code=400, detail=f"Model profile '{body.model_profile_id}' not found."
                )
        if body.assigned_provider and body.assigned_model_id:
            unlocked = _unlocked_payload(user.data_dir)
            allowed = any(
                m["provider"] == body.assigned_provider.lower()
                and m["model_id"] == body.assigned_model_id
                for m in unlocked["models"]
            )
            if not allowed:
                raise HTTPException(
                    status_code=400,
                    detail="That model is locked. Add a valid API key or connect the account first.",
                )
        store = AgentRoleStore(user.data_dir / "agents")
        try:
            updated = store.update_role(role_id, body.model_dump(exclude_unset=True))
        except AgentRoleError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"role": updated.to_dict()}

    @router.post("/agents/roles/reset")
    async def reset_agent_roles(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        roles = AgentRoleStore(user.data_dir / "agents").reset_defaults()
        return {"roles": [r.to_dict() for r in roles]}

    @router.post("/workflow/plan")
    async def plan_workflow(
        body: WorkflowPlanBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        roles = AgentRoleStore(user.data_dir / "agents").list_roles()
        return WorkflowManager(roles).plan(body.prompt)

    # ── Live Linux Agent Screen & Movement Streaming (WS + SSE) ─────────────
    @router.get("/screen/config")
    async def get_screen_config() -> dict[str, Any]:
        return streamer.config.to_dict()

    @router.put("/screen/config")
    async def update_screen_config(body: ScreenConfigBody) -> dict[str, Any]:
        cfg = streamer.update_config(body.model_dump(exclude_unset=True))
        return cfg.to_dict()

    @router.post("/screen/cursor")
    async def update_cursor_telemetry(body: CursorTelemetryBody) -> dict[str, Any]:
        return streamer.record_cursor(**body.model_dump())

    @router.get("/screen/stream")
    async def sse_screen_stream(request: Request) -> StreamingResponse:
        async def event_gen():
            async for ev in streamer.stream_events():
                if await request.is_disconnected():
                    break
                yield format_sse(ev)

        return StreamingResponse(
            event_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @router.websocket("/screen/ws")
    async def ws_screen_stream(ws: WebSocket) -> None:
        await ws.accept()
        stop = asyncio.Event()
        sub_q = streamer.subscribe()

        async def push_frames() -> None:
            async for ev in streamer.stream_events(stop_event=stop):
                await ws.send_json(ev)

        async def push_telemetry() -> None:
            while not stop.is_set():
                ev = await sub_q.get()
                await ws.send_json(ev)

        frame_task = asyncio.create_task(push_frames())
        tel_task = asyncio.create_task(push_telemetry())
        try:
            while True:
                msg = await ws.receive_json()
                if isinstance(msg, dict) and msg.get("type") == "config":
                    streamer.update_config(msg)
        except WebSocketDisconnect:
            pass
        finally:
            stop.set()
            streamer.unsubscribe(sub_q)
            frame_task.cancel()
            tel_task.cancel()
            await asyncio.gather(frame_task, tel_task, return_exceptions=True)

    # ── NVIDIA API Orchestration (non-blocking worker thread) ───────────────
    @router.get("/nvidia/catalog")
    async def nvidia_catalog() -> dict[str, Any]:
        return {"base_url": NVIDIA_DEFAULT_BASE_URL, "models": NVIDIA_MODEL_CATALOG}

    @router.get("/nvidia/status")
    async def nvidia_status(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        cfg = _load_nvidia_store(user.data_dir / "models")
        return NvidiaOrchestrator(cfg).status_summary()

    @router.put("/nvidia/config")
    async def nvidia_configure(
        body: NvidiaKeyBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        models_dir = user.data_dir / "models"
        cfg = _load_nvidia_store(models_dir)
        if body.api_key.strip():
            cfg.api_key = body.api_key.strip()
        if body.base_url.strip():
            cfg.base_url = body.base_url.strip()
        _save_nvidia_store(models_dir, cfg)
        return NvidiaOrchestrator(cfg).status_summary()

    @router.put("/nvidia/routes/{role_id}")
    async def nvidia_update_route(
        role_id: str,
        body: NvidiaRouteBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        models_dir = user.data_dir / "models"
        cfg = _load_nvidia_store(models_dir)
        orch = NvidiaOrchestrator(cfg)
        try:
            route = orch.set_route(role_id, body.model_ids)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _save_nvidia_store(models_dir, cfg)
        return {"role_id": role_id, "route": route}

    @router.post("/nvidia/orchestrate")
    async def nvidia_orchestrate(
        body: NvidiaOrchestrateBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        cfg = _load_nvidia_store(user.data_dir / "models")
        orch = NvidiaOrchestrator(cfg)
        try:
            result = await asyncio.to_thread(
                orch.chat_completion,
                role=body.role,
                messages=body.messages,
                temperature=body.temperature,
                max_tokens=body.max_tokens,
            )
        except NvidiaOrchestrationError as exc:
            raise HTTPException(
                status_code=502,
                detail={"error": str(exc), "attempts": exc.attempts},
            ) from exc
        return {
            "model_used": result.model_used,
            "role": result.role,
            "content": result.content,
            "latency_ms": result.latency_ms,
            "attempts": result.attempts,
        }


    # ── Google Drive Cloud Storage Sync & .gguf Model Vault ─────────────────
    @router.get("/gdrive/status")
    async def gdrive_status(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        return GoogleDriveStore(user.data_dir / "cloud").public_status()

    @router.put("/gdrive/credentials")
    async def gdrive_save_credentials(
        body: GDriveCredentialsBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = GoogleDriveStore(user.data_dir / "cloud")
        try:
            return store.save_credentials(**body.model_dump())
        except GoogleDriveError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/gdrive/oauth/start")
    async def gdrive_oauth_start(
        body: GDriveStartBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = GoogleDriveStore(user.data_dir / "cloud")
        try:
            return store.start_oauth_flow(body.redirect_uri)
        except GoogleDriveError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/gdrive/oauth/exchange")
    async def gdrive_oauth_exchange(
        body: GDriveExchangeBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = GoogleDriveStore(user.data_dir / "cloud")
        try:
            return await asyncio.to_thread(
                store.exchange_code,
                code=body.code,
                state=body.state,
                redirect_uri=body.redirect_uri,
            )
        except GoogleDriveError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/gdrive/disconnect")
    async def gdrive_disconnect(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        return GoogleDriveStore(user.data_dir / "cloud").disconnect()

    @router.get("/gdrive/quota")
    async def gdrive_quota(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = GoogleDriveStore(user.data_dir / "cloud")
        try:
            return await asyncio.to_thread(store.refresh_quota)
        except GoogleDriveError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.put("/gdrive/settings")
    async def gdrive_update_settings(
        body: GDriveSettingsBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        return GoogleDriveStore(user.data_dir / "cloud").update_settings(
            auto_clean_local=body.auto_clean_local
        )

    @router.post("/gdrive/sync")
    async def gdrive_sync(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = GoogleDriveStore(user.data_dir / "cloud")
        try:
            return await asyncio.to_thread(store.sync_and_free_local, user.data_dir)
        except GoogleDriveError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.get("/gdrive/models")
    async def gdrive_models(
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = GoogleDriveStore(user.data_dir / "cloud")
        local_list = await asyncio.to_thread(store.list_local_gguf, user.data_dir / "models")
        try:
            cloud_list = await asyncio.to_thread(store.list_cloud_models)
        except GoogleDriveError:
            cloud_list = []
        return {"local": local_list, "cloud": cloud_list}

    @router.post("/gdrive/models/offload")
    async def gdrive_offload_model(
        body: GDriveOffloadBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = GoogleDriveStore(user.data_dir / "cloud")
        try:
            return await asyncio.to_thread(store.upload_file, Path(body.local_path), to_models=True)
        except GoogleDriveError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @router.post("/gdrive/models/download")
    async def gdrive_download_model(
        body: GDriveDownloadBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        store = GoogleDriveStore(user.data_dir / "cloud")
        try:
            return await asyncio.to_thread(
                store.download_model, body.file_id, user.data_dir / "models", body.filename
            )
        except GoogleDriveError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    
    # --- NVIDIA Live Probe & Chat Terminal Side Tab ---
    class TerminalRunBody(BaseModel):
        command: str
        cwd: str = ""
        timeout: float = 15.0

    class NvidiaProbeBody(BaseModel):
        api_key: str = ""
        base_url: str = NVIDIA_DEFAULT_BASE_URL

    @router.post("/providers/nvidia/probe")
    async def nvidia_probe(
        body: NvidiaProbeBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        user = _require_user(authorization, request)
        key = body.api_key.strip()
        if not key:
            ks = ProviderKeyStore(user.data_dir)
            key = ks.get_key("nvidia")
        return await asyncio.to_thread(probe_nvidia_key, key, body.base_url or NVIDIA_DEFAULT_BASE_URL)

    @router.post("/terminal/run")
    async def terminal_run(
        body: TerminalRunBody,
        request: Request,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        import subprocess
        import time as _t

        user = _require_user(authorization, request)
        cmd = body.command.strip()
        if not cmd:
            raise HTTPException(status_code=400, detail="Command cannot be empty.")
        run_cwd = Path(body.cwd).expanduser() if body.cwd.strip() else user.data_dir
        if not run_cwd.exists() or not run_cwd.is_dir():
            run_cwd = user.data_dir
        timeout = max(1.0, min(float(body.timeout or 15.0), 30.0))

        def _exec() -> dict[str, Any]:
            started = _t.monotonic()
            try:
                proc = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=str(run_cwd),
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                )
                return {
                    "ok": proc.returncode == 0,
                    "returncode": proc.returncode,
                    "stdout": proc.stdout[-16000:],
                    "stderr": proc.stderr[-8000:],
                    "cwd": str(run_cwd),
                    "duration_ms": round((_t.monotonic() - started) * 1000.0, 1),
                }
            except subprocess.TimeoutExpired as exc:
                return {
                    "ok": False,
                    "returncode": -1,
                    "stdout": (exc.stdout or "")[-8000:] if isinstance(exc.stdout, str) else "",
                    "stderr": f"Command timed out after {timeout}s",
                    "cwd": str(run_cwd),
                    "duration_ms": round((_t.monotonic() - started) * 1000.0, 1),
                }

        return await asyncio.to_thread(_exec)

    return router
