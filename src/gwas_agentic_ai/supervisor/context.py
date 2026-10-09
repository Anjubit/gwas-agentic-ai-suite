"""Bounded provider context, per-step JSON schema, and the versioned prompt template.

The context is an allowlisted projection of SupervisorStateV1: artifact IDs and roles (never paths or
URIs), stage/gate outcomes, observation statuses and counters. It never contains file contents,
environment variables, tool stderr, literature text, or scientific values.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gwas_agentic_ai.contracts.agent import HumanReviewReason
from gwas_agentic_ai.contracts.enums import AgentActionName
from gwas_agentic_ai.contracts.supervisor import (
    ARTIFACT_ID_PATTERN,
    SupervisorPolicyV1,
    SupervisorStateV1,
)
from gwas_agentic_ai.llm.scripted import CONTEXT_PREFIX

from .errors import PromptTemplateError
from .hashing import canonical_json, text_sha256
from .router import action_inputs, available_actions

DEFAULT_PROMPT_PATH = Path(__file__).resolve().parents[3] / "prompts" / "supervisor" / "supervisor.v1.md"
_FRONT_MATTER = re.compile(r"\A---\n(?P<meta>.*?)\n---\n(?P<body>.*)\Z", re.S)


@dataclass(frozen=True)
class PromptTemplate:
    template_id: str
    version: str
    body: str
    sha256: str

    @classmethod
    def load(cls, path: Path = DEFAULT_PROMPT_PATH) -> "PromptTemplate":
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise PromptTemplateError(f"cannot read prompt template {path}: {exc}") from exc
        match = _FRONT_MATTER.match(raw)
        if not match:
            raise PromptTemplateError("prompt template requires YAML-style front matter")
        meta = dict(
            line.split(":", 1) for line in match.group("meta").splitlines() if ":" in line
        )
        meta = {key.strip(): value.strip() for key, value in meta.items()}
        if not meta.get("prompt_name") or not meta.get("prompt_version"):
            raise PromptTemplateError("prompt template requires prompt_name and prompt_version")
        return cls(meta["prompt_name"], meta["prompt_version"], match.group("body").strip(), text_sha256(raw))

    def require(self, policy: SupervisorPolicyV1) -> None:
        if (self.template_id, self.version) != (policy.prompt_template_id, policy.prompt_template_version):
            raise PromptTemplateError("prompt template identity differs from the Supervisor policy")


def build_context(state: SupervisorStateV1, policy: SupervisorPolicyV1) -> dict[str, Any]:
    action_by_id = {action.action_id: action.action.value for action in state.actions}
    return {
        "run_id": state.run_id,
        "stage": state.stage.value,
        "step": state.step,
        "max_steps": policy.max_steps,
        "available_actions": [action.value for action in available_actions(state, policy)],
        "action_inputs": action_inputs(state, policy),
        "artifacts": [
            {"artifact_id": artifact_id, "role": role}
            for role, artifact_id in sorted(state.current_roles.items())
        ],
        "stage_results": [
            {"action": item.action.value, "gate": item.gate.value,
             "gate_key": item.gate_key.value if item.gate_key else None, "rule_id": item.rule_id}
            for item in state.stage_results
        ],
        "open_gate": None if state.open_gate is None else {
            "action": state.open_gate.action.value, "gate": state.open_gate.gate.value,
            "gate_key": state.open_gate.gate_key.value if state.open_gate.gate_key else None,
        },
        "recent_observations": [
            {"action": action_by_id.get(item.action_id), "status": item.status.value,
             "retryable": item.retryable, "warning_count": len(item.warnings), "error_count": len(item.errors)}
            for item in state.observations[-3:]
        ],
        "counters": {
            "consecutive_blocks": state.counters.consecutive_blocks,
            "identical_action_streak": state.counters.identical_action_streak,
            "tool_failures": dict(sorted(state.counters.tool_failures.items())),
        },
        "review_history": [
            {"review_id": item.review_id, "decision": item.decision.value} for item in state.review_decisions
        ],
    }


def proposal_schema(available: list[AgentActionName]) -> dict[str, Any]:
    """JSON schema for SupervisorProposalV1 with the action enum restricted to the legal set."""
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "action": {"type": "string", "enum": [action.value for action in available]},
            "input_artifact_ids": {
                "type": "array", "maxItems": 16, "uniqueItems": True,
                "items": {"type": "string", "pattern": ARTIFACT_ID_PATTERN},
            },
            "reason": {"type": "string", "minLength": 1, "maxLength": 500},
            "review_reason": {"type": ["string", "null"], "enum": [*[item.value for item in HumanReviewReason], None]},
        },
        "required": ["action", "input_artifact_ids", "reason"],
    }


def render_prompt(template: PromptTemplate, context: dict[str, Any]) -> tuple[str, str, str]:
    """Return (system prompt, user prompt, prompt SHA256)."""
    user = CONTEXT_PREFIX + canonical_json(context)
    return template.body, user, text_sha256(template.body + "\n\n" + user)


def context_sha256(context: dict[str, Any]) -> str:
    return text_sha256(json.dumps(context, sort_keys=True, separators=(",", ":")))
