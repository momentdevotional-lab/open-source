"""Intelligent Workflow Manager for 5-slot role-based multi-step orchestration.

When a user submits a multi-step prompt (e.g., "Research X on the web, write the Python script,
and run it on the Linux desktop"), the manager decomposes the request into ordered steps and
routes each step to the exact model assigned by the user to that role slot:
1. ``chat`` — Chat & General Assistant
2. ``coding`` — Coding & Terminal
3. ``web_search`` — Web Search & Research
4. ``computer_use`` — Screen & Linux Computer Control
5. ``automation`` — Automation & Workflow Orchestrator
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from .roles import AgentRoleConfig

_ROLE_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "web_search",
        (
            "research",
            "search",
            "look up",
            "browse",
            "web",
            "google",
            "docs",
            "documentation",
            "find online",
            "latest",
            "news",
            "compare",
        ),
    ),
    (
        "coding",
        (
            "code",
            "script",
            "python",
            "javascript",
            "typescript",
            "refactor",
            "debug",
            "fix bug",
            "write a",
            "implement",
            "function",
            "compile",
            "test",
            "terminal",
            "shell",
            "command",
            "bash",
        ),
    ),
    (
        "computer_use",
        (
            "desktop",
            "linux",
            "screen",
            "click",
            "window",
            "mouse",
            "keyboard",
            "open app",
            "gui",
            "screenshot",
            "run it on",
        ),
    ),
    (
        "automation",
        (
            "automate",
            "workflow",
            "schedule",
            "pipeline",
            "orchestrate",
            "cron",
            "trigger",
            "webhook",
            "sync",
        ),
    ),
)


@dataclass
class WorkflowStep:
    index: int
    role_id: str
    role_name: str
    instruction: str
    assigned_model: str | None
    assigned_provider: str | None
    requires_sentinel_approval: bool
    status: str = "planned"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _split_clauses(prompt: str) -> list[str]:
    """Split a multi-step prompt into actionable clauses without breaking short requests."""
    cleaned = prompt.strip()
    if not cleaned:
        return []
    parts = re.split(
        r"\s*(?:;\s*|\band then\b|\bthen\b|,\s*(?:and\s+)?(?=(?:write|run|open|search|research|click|test|deploy|create|automate|schedule)\b))\s*",
        cleaned,
        flags=re.IGNORECASE,
    )
    out = [p.strip(" .") for p in parts if p.strip(" .")]
    return out or [cleaned]


def _classify_clause(clause: str) -> str:
    low = clause.lower()
    scores: dict[str, int] = {}
    for role_id, words in _ROLE_KEYWORDS:
        hits = sum(1 for w in words if w in low)
        if hits:
            scores[role_id] = hits
    if not scores:
        return "chat"
    return max(scores.items(), key=lambda item: item[1])[0]


class WorkflowManager:
    """Routes multi-step prompts across the user's 5 configured workflow role slots."""

    def __init__(self, roles: list[AgentRoleConfig]) -> None:
        self.roles = {r.role_id: r for r in roles}

    def plan(self, prompt: str) -> dict[str, Any]:
        clauses = _split_clauses(prompt)
        steps: list[WorkflowStep] = []
        warnings: list[str] = []
        for idx, clause in enumerate(clauses, start=1):
            role_id = _classify_clause(clause)
            role = self.roles.get(role_id) or self.roles.get("chat")
            if role is None:
                continue
            model_id = role.assigned_model_id or role.model_profile_id
            provider = role.assigned_provider
            if not model_id:
                warnings.append(
                    f"Step {idx} ({role.name}) has no assigned model yet. Configure a key or account in Settings."
                )
            steps.append(
                WorkflowStep(
                    index=idx,
                    role_id=role.role_id,
                    role_name=role.name,
                    instruction=clause,
                    assigned_model=model_id,
                    assigned_provider=provider,
                    requires_sentinel_approval=role.requires_sentinel_approval,
                )
            )
        return {
            "prompt": prompt,
            "step_count": len(steps),
            "steps": [s.to_dict() for s in steps],
            "warnings": warnings,
            "ready": len(steps) > 0 and len(warnings) == 0,
        }
