"""Policy condition DSL schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class PolicyCondition(BaseModel):
    field: str  # dot-path: "severity", "remediation.involves_production"
    operator: str  # eq, neq, in, gt, lt, contains
    value: Any


class PolicyDecision(BaseModel):
    action: str  # require_approval, auto_approve, block
    matched_policy_name: str | None = None
    explanation: str = ""
