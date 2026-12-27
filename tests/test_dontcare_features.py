"""Comprehensive unit & integration tests for DON'T CARE independent features."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dontcare.agent.roles import ROLE_ORDER, AgentRoleError, AgentRoleStore
from dontcare.auth.local_auth import (
    MAX_FAILED_ATTEMPTS,
    AccountLockedError,
    AuthError,
    LocalAccountStore,
    hash_password,
    verify_password,
)
from dontcare.llm.model_profiles import (
    MAX_PROFILES_PER_USER,
    ModelProfileError,
    ModelProfileStore,
)
from dontcare.llm.nvidia_orchestrator import (
    NVIDIA_MODEL_CATALOG,
    NvidiaConfig,
    NvidiaOrchestrationError,
    NvidiaOrchestrator,
)
from dontcare.server.dontcare_api import create_dontcare_router


class TestLocalAuth:
    def test_scrypt_hash_and_verify(self) -> None:
        h1 = hash_password("super-secret-pass")
        h2 = hash_password("super-secret-pass")
        assert h1.startswith("scrypt$")
        assert h1 != h2  # unique random salt per hash
        assert verify_password("super-secret-pass", h1) is True
        assert verify_password("wrong-password", h1) is False

    def test_register_login_isolate_logout_delete(self, tmp_path: Path) -> None:
        store = LocalAccountStore(tmp_path)
        s1 = store.register("Alice@Example.com", "password123", "Alice")
        s2 = store.register("bob@example.com", "password456", "Bob")

        assert s1.user.email == "alice@example.com"
        assert s1.user.email_verified is False
        assert s1.user.data_dir != s2.user.data_dir
        assert s1.user.data_dir.exists()
        assert s2.user.data_dir.exists()

        # Duplicate email rejected
        with pytest.raises(AuthError):
            store.register("alice@example.com", "anotherpass99")

        # Resolve session works and logout invalidates it
        assert store.resolve_session(s1.token) is not None
        assert store.logout(s1.token) is True
        assert store.resolve_session(s1.token) is None

        # Password change works
        store.change_password(s1.user.user_id, "password123", "newpassword999")
        with pytest.raises(AuthError):
            store.login("alice@example.com", "password123")
        s1b = store.login("alice@example.com", "newpassword999")
        assert s1b.user.user_id == s1.user.user_id

        # Delete removes user & isolated directory
        alice_dir = s1.user.data_dir
        assert store.delete_account(s1.user.user_id, "newpassword999") is True
        assert not alice_dir.exists()
        assert s2.user.data_dir.exists()  # Bob unaffected

    def test_bruteforce_lockout(self, tmp_path: Path) -> None:
        store = LocalAccountStore(tmp_path)
        store.register("user@local.test", "correcthorsebattery")
        now = 1000.0
        for _ in range(MAX_FAILED_ATTEMPTS - 1):
            with pytest.raises(AuthError):
                store.login("user@local.test", "wrongpass", now=now)
        with pytest.raises(AccountLockedError) as exc_info:
            store.login("user@local.test", "wrongpass", now=now)
        assert exc_info.value.retry_after_seconds > 0
        # Even correct password blocked while locked
        with pytest.raises(AccountLockedError):
            store.login("user@local.test", "correcthorsebattery", now=now + 5)
        # Allowed after cooldown
        session = store.login("user@local.test", "correcthorsebattery", now=now + 60)
        assert session.user.email == "user@local.test"


class TestModelProfiles:
    def test_max_ten_profiles_and_key_masking(self, tmp_path: Path) -> None:
        store = ModelProfileStore(tmp_path)
        for i in range(MAX_PROFILES_PER_USER):
            p = store.add_profile(
                name=f"Profile {i}",
                provider="nvidia" if i % 2 == 0 else "bailian",
                model_id=f"model-{i}",
                api_key=f"nvapi-secret-key-{i:04d}",
            )
            pub = p.to_public_dict()
            assert pub["has_api_key"] is True
            assert "secret-key" not in pub["api_key_masked"]

        with pytest.raises(ModelProfileError):
            store.add_profile(name="Overflow", provider="openai", model_id="gpt-4o")

        # Removing one allows adding again
        first = store.list_profiles()[0]
        assert store.remove_profile(first.id) is True
        extra = store.add_profile(name="Replacement", provider="ollama", model_id="qwen2.5:14b")
        assert extra.provider == "ollama"
        assert len(store.list_profiles()) == MAX_PROFILES_PER_USER


class TestAgentRoles:
    def test_exact_five_roles_and_terminal_safety_invariant(self, tmp_path: Path) -> None:
        store = AgentRoleStore(tmp_path)
        roles = store.list_roles()
        assert len(roles) == 5
        assert tuple(r.role_id for r in roles) == ROLE_ORDER

        # Terminal control requires Sentinel approval and cannot be bypassed
        updated = store.update_role(
            "terminal_control",
            {"model_profile_id": "mp_abc123", "temperature": 0.05},
        )
        assert updated.requires_sentinel_approval is True
        assert updated.model_profile_id == "mp_abc123"
        assert store.can_use_tool("terminal_control", "shell_exec") is True
        assert store.can_use_tool("research", "shell_exec") is False

        with pytest.raises(AgentRoleError):
            store.update_role("nonexistent_role", {"enabled": False})


class TestNvidiaOrchestrator:
    def test_fallback_chain_recovers_from_429(self) -> None:
        calls: list[str] = []

        def fake_transport(
            url: str,
            headers: dict[str, str],
            payload: dict[str, Any],
            timeout: float,
        ) -> tuple[int, dict[str, Any]]:
            model = payload["model"]
            calls.append(model)
            if model == "qwen/qwen2.5-coder-32b-instruct":
                return 429, {"error": "rate limit"}
            return 200, {"choices": [{"message": {"content": "def ok(): return True"}}]}

        cfg = NvidiaConfig(api_key="nvapi-test-12345", max_retries_per_model=0)
        orch = NvidiaOrchestrator(cfg, transport=fake_transport, sleep_fn=lambda _: None)
        res = orch.chat_completion(
            role="coding",
            messages=[{"role": "user", "content": "Write a function"}],
        )
        assert res.model_used == "deepseek-ai/deepseek-r1"
        assert "def ok()" in res.content
        assert calls[:2] == ["qwen/qwen2.5-coder-32b-instruct", "deepseek-ai/deepseek-r1"]

    def test_missing_key_raises_clean_error(self) -> None:
        orch = NvidiaOrchestrator(NvidiaConfig(api_key=""))
        with pytest.raises(NvidiaOrchestrationError):
            orch.chat_completion(role="chat_control", messages=[{"role": "user", "content": "hi"}])

    def test_catalog_contains_real_nvidia_models(self) -> None:
        ids = {m["id"] for m in NVIDIA_MODEL_CATALOG}
        assert "meta/llama-3.3-70b-instruct" in ids
        assert "qwen/qwen2.5-coder-32b-instruct" in ids
        assert "deepseek-ai/deepseek-r1" in ids


class TestDontCareFastAPIRouter:
    def test_end_to_end_api_flow(self, tmp_path: Path) -> None:
        app = FastAPI()
        app.include_router(create_dontcare_router(tmp_path))
        client = TestClient(app)

        status = client.get("/api/local-auth/status")
        assert status.status_code == 200
        body = status.json()
        assert body["local_only"] is True
        assert body["email_verification"] is False
        assert body["allowances_enabled"] is False
        assert body["max_model_profiles"] == 10

        reg = client.post(
            "/api/local-auth/register",
            json={"email": "dev@local.test", "password": "strongpassword1"},
        )
        assert reg.status_code == 200
        token = reg.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}

        # Create NVIDIA & Qwen model profiles
        mp1 = client.post(
            "/api/models/profiles",
            headers=headers,
            json={
                "name": "NVIDIA Llama 70B",
                "provider": "nvidia",
                "model_id": "meta/llama-3.3-70b-instruct",
                "api_base": "https://integrate.api.nvidia.com/v1",
                "api_key": "nvapi-demo-key-9999",
            },
        )
        assert mp1.status_code == 200
        pid = mp1.json()["profile"]["id"]
        assert "demo-key" not in mp1.json()["profile"]["api_key_masked"]

        # Assign to coding agent role
        roles_res = client.get("/api/agents/roles", headers=headers)
        assert roles_res.status_code == 200
        assert roles_res.json()["count"] == 5

        upd = client.put(
            "/api/agents/roles/coding",
            headers=headers,
            json={"model_profile_id": pid, "temperature": 0.1},
        )
        assert upd.status_code == 200
        assert upd.json()["role"]["model_profile_id"] == pid

        # Configure NVIDIA orchestration key & custom route
        nv = client.put(
            "/api/nvidia/config",
            headers=headers,
            json={"api_key": "nvapi-orch-key-1234"},
        )
        assert nv.status_code == 200
        assert nv.json()["configured"] is True

        route_upd = client.put(
            "/api/nvidia/routes/coding",
            headers=headers,
            json={"model_ids": ["qwen/qwen2.5-coder-32b-instruct", "deepseek-ai/deepseek-r1"]},
        )
        assert route_upd.status_code == 200
        assert route_upd.json()["route"][0] == "qwen/qwen2.5-coder-32b-instruct"

        # Verify providers.json contains NVIDIA & Qwen
        providers_path = Path(__file__).resolve().parents[1] / "nanomuse" / "llm" / "providers.json"
        pdata = json.loads(providers_path.read_text(encoding="utf-8"))
        pids = {p["id"] for p in pdata["providers"]}
        assert "nvidia" in pids
        assert "bailian" in pids
