"""Exactly five specialized, configurable AI workflow slots for Don't Care AI.

Roles:
1. Chat & General Assistant (``chat``)
2. Coding & Terminal (``coding``)
3. Web Search & Research (``web_search``)
4. Screen & Linux Computer Control (``computer_use``)
5. Automation & Workflow Orchestrator (``automation``)

Backward compatibility:
- Legacy role IDs (``chat_control``, ``terminal_control``, ``research``) migrate automatically.
- Computer Control and Automation keep Sentinel approval checks active for destructive actions.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROLE_ORDER = (
    "chat",
    "coding",
    "web_search",
    "computer_use",
    "automation",
)

LEGACY_ROLE_MAP: dict[str, str] = {
    "chat_control": "chat",
    "terminal_control": "computer_use",
    "research": "web_search",
}


def normalize_role_id(role_id: str) -> str:
    rid = role_id.strip().lower()
    return LEGACY_ROLE_MAP.get(rid, rid)


@dataclass
class AgentRoleConfig:
    role_id: str
    name: str
    description: str
    model_profile_id: str | None
    system_instructions: str
    allowed_tools: list[str]
    requires_sentinel_approval: bool
    assigned_provider: str | None = None
    assigned_model_id: str | None = None
    enabled: bool = True
    temperature: float = 0.2
    status: str = "idle"
    last_error: str | None = None
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def default_agent_roles() -> list[AgentRoleConfig]:
    """Return the exact five default specialized workflow slot configurations."""
    now = time.time()
    return [
        AgentRoleConfig(
            role_id="chat",
            name="Chat & General Assistant",
            description="Conversational coordinator, intent routing, memory recall, and user responses.",
            model_profile_id=None,
            system_instructions=(
                "You are the Don't Care Assistant. Answer clearly, recall relevant local memory "
                "when helpful, and delegate specialized work (coding, web search, computer control, "
                "automation) to the matching workflow slot."
            ),
            allowed_tools=["memory_search", "memory_save", "dispatch_role", "ask_user"],
            requires_sentinel_approval=False,
            enabled=True,
            temperature=0.4,
            updated_at=now,
        ),
        AgentRoleConfig(
            role_id="coding",
            name="Coding & Terminal",
            description="Code generation, debugging, refactoring, shell commands, and test execution.",
            model_profile_id=None,
            system_instructions=(
                "You are the Coding & Terminal specialist for Don't Care AI. Inspect existing code "
                "before editing, make minimal targeted changes, propose auditable shell commands, "
                "and run tests to verify."
            ),
            allowed_tools=[
                "read_file",
                "write_file",
                "edit_file",
                "list_dir",
                "search_code",
                "shell_exec",
                "run_tests",
            ],
            requires_sentinel_approval=True,
            enabled=True,
            temperature=0.15,
            updated_at=now,
        ),
        AgentRoleConfig(
            role_id="web_search",
            name="Web Search & Research",
            description="Web research, documentation reading, source verification, and synthesis.",
            model_profile_id=None,
            system_instructions=(
                "You are the Web Search & Research specialist for Don't Care AI. Verify claims "
                "against primary sources, cite URLs or file references accurately, and distinguish "
                "verified facts from estimates."
            ),
            allowed_tools=["web_search", "web_browse", "read_file", "memory_search"],
            requires_sentinel_approval=False,
            enabled=True,
            temperature=0.2,
            updated_at=now,
        ),
        AgentRoleConfig(
            role_id="computer_use",
            name="Screen & Linux Computer Control",
            description="Live Linux desktop control, X11/Wayland GUI actions, cursor movement, and apps.",
            model_profile_id=None,
            system_instructions=(
                "You are the Screen & Linux Computer Control specialist for Don't Care AI. "
                "Observe the screen carefully before acting, report each step clearly, and never "
                "bypass Sentinel approval checks for destructive operations."
            ),
            allowed_tools=["screen_capture", "mouse_move", "mouse_click", "keyboard_type", "shell_exec"],
            requires_sentinel_approval=True,
            enabled=True,
            temperature=0.1,
            updated_at=now,
        ),
        AgentRoleConfig(
            role_id="automation",
            name="Automation & Workflow Orchestrator",
            description="Multi-step task routing, scheduled routines, MCP workflows, and app integrations.",
            model_profile_id=None,
            system_instructions=(
                "You are the Automation & Workflow Orchestrator for Don't Care AI. Coordinate "
                "multi-step plans across Chat, Coding, Web Search, and Computer Control, and "
                "request confirmation before any external write or irreversible action."
            ),
            allowed_tools=["dispatch_role", "mcp_call", "oauth_action", "schedule_task", "goal_update"],
            requires_sentinel_approval=True,
            enabled=True,
            temperature=0.2,
            updated_at=now,
        ),
    ]


class AgentRoleError(ValueError):
    """Raised when an invalid agent role operation is requested."""


class AgentRoleStore:
    """Persists the five specialized workflow slot configurations per local user."""

    def __init__(self, user_dir: Path) -> None:
        self.user_dir = Path(user_dir)
        self.user_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.user_dir / "agent_roles.json"

    def _load_map(self) -> dict[str, AgentRoleConfig]:
        defaults = {r.role_id: r for r in default_agent_roles()}
        if not self.path.exists():
            return defaults
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return defaults
        items = raw.get("roles", []) if isinstance(raw, dict) else []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            rid = normalize_role_id(str(entry.get("role_id", "")))
            if rid not in defaults:
                continue
            base = defaults[rid]
            defaults[rid] = AgentRoleConfig(
                role_id=rid,
                name=str(entry.get("name", base.name)),
                description=str(entry.get("description", base.description)),
                model_profile_id=entry.get("model_profile_id"),
                assigned_provider=entry.get("assigned_provider"),
                assigned_model_id=entry.get("assigned_model_id"),
                system_instructions=str(entry.get("system_instructions", base.system_instructions)),
                allowed_tools=list(entry.get("allowed_tools", base.allowed_tools)),
                # Safety floor: computer_use always requires Sentinel approval
                requires_sentinel_approval=True
                if rid == "computer_use"
                else bool(entry.get("requires_sentinel_approval", base.requires_sentinel_approval)),
                enabled=bool(entry.get("enabled", base.enabled)),
                temperature=float(entry.get("temperature", base.temperature)),
                status=str(entry.get("status", "idle")),
                last_error=entry.get("last_error"),
                updated_at=float(entry.get("updated_at", base.updated_at)),
            )
        return defaults

    def _save_map(self, role_map: dict[str, AgentRoleConfig]) -> None:
        payload = {
            "version": 2,
            "roles": [role_map[rid].to_dict() for rid in ROLE_ORDER],
        }
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def list_roles(self) -> list[AgentRoleConfig]:
        role_map = self._load_map()
        return [role_map[rid] for rid in ROLE_ORDER]

    def get_role(self, role_id: str) -> AgentRoleConfig:
        rid = normalize_role_id(role_id)
        role_map = self._load_map()
        if rid not in role_map:
            raise AgentRoleError(f"Unknown agent role '{role_id}'. Valid roles: {', '.join(ROLE_ORDER)}.")
        return role_map[rid]

    def update_role(self, role_id: str, updates: dict[str, Any]) -> AgentRoleConfig:
        rid = normalize_role_id(role_id)
        role_map = self._load_map()
        if rid not in role_map:
            raise AgentRoleError(f"Unknown agent role '{role_id}'.")
        role = role_map[rid]
        if "model_profile_id" in updates:
            val = updates["model_profile_id"]
            role.model_profile_id = str(val).strip() if val else None
        if "assigned_provider" in updates:
            val = updates["assigned_provider"]
            role.assigned_provider = str(val).strip().lower() if val else None
        if "assigned_model_id" in updates:
            val = updates["assigned_model_id"]
            role.assigned_model_id = str(val).strip() if val else None
        if "system_instructions" in updates and updates["system_instructions"] is not None:
            role.system_instructions = str(updates["system_instructions"]).strip()
        if "enabled" in updates and updates["enabled"] is not None:
            role.enabled = bool(updates["enabled"])
        if "temperature" in updates and updates["temperature"] is not None:
            t = float(updates["temperature"])
            if not (0.0 <= t <= 2.0):
                raise AgentRoleError("Temperature must be between 0.0 and 2.0.")
            role.temperature = t
        if "status" in updates and updates["status"] is not None:
            role.status = str(updates["status"])
        if "last_error" in updates:
            role.last_error = str(updates["last_error"]) if updates["last_error"] else None
        if rid == "computer_use":
            role.requires_sentinel_approval = True
        role.updated_at = time.time()
        self._save_map(role_map)
        return role

    def clear_provider_assignments(self, provider: str) -> int:
        """Immediately clear role assignments belonging to a removed/disconnected provider."""
        pid = provider.strip().lower()
        role_map = self._load_map()
        cleared = 0
        for role in role_map.values():
            if (role.assigned_provider or "").lower() == pid:
                role.assigned_provider = None
                role.assigned_model_id = None
                role.updated_at = time.time()
                cleared += 1
        if cleared:
            self._save_map(role_map)
        return cleared

    def can_use_tool(self, role_id: str, tool_name: str) -> bool:
        role = self.get_role(role_id)
        return role.enabled and tool_name in role.allowed_tools

    def reset_defaults(self) -> list[AgentRoleConfig]:
        defaults = {r.role_id: r for r in default_agent_roles()}
        self._save_map(defaults)
        return [defaults[rid] for rid in ROLE_ORDER]
