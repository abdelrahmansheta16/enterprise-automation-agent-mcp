"""LangGraph state schema for CI/CD failure investigation workflow."""

from __future__ import annotations

from typing import Annotated, Any, Optional

from langgraph.graph import add_messages
from langchain_core.messages import BaseMessage
from typing_extensions import TypedDict


def merge_evidence(existing: list[dict], new: list[dict]) -> list[dict]:
    """Reducer that appends new evidence items to the existing list."""
    return existing + new


def merge_components(existing: list[str], new: list[str]) -> list[str]:
    """Reducer that merges affected components (dedup)."""
    return list(set(existing + new))


def merge_remediation(existing: list[dict], new: list[dict]) -> list[dict]:
    """Reducer that appends new remediation steps."""
    return existing + new


class InvestigationState(TypedDict):
    # Trigger information
    repo: str
    branch: str
    build_id: str
    failure_type: str  # build_failure, test_failure, deploy_failure
    workflow_run_id: str

    # Messages for LLM context
    messages: Annotated[list[BaseMessage], add_messages]

    # Triage results
    severity: str  # low, medium, high, critical
    failure_category: str  # compilation, test, dependency, infrastructure, config

    # Evidence collected (appended by each node)
    evidence: Annotated[list[dict[str, Any]], merge_evidence]

    # Analysis results from each phase
    ci_logs_analysis: Optional[dict[str, Any]]
    code_review_analysis: Optional[dict[str, Any]]
    environment_analysis: Optional[dict[str, Any]]

    # Root cause determination
    root_cause: Optional[str]
    confidence_score: float
    affected_components: Annotated[list[str], merge_components]

    # Remediation
    remediation_steps: Annotated[list[dict[str, Any]], merge_remediation]
    requires_approval: bool

    # Approval
    approval_status: Optional[str]  # pending, approved, rejected
    approval_id: Optional[str]

    # Report
    report_generated: bool
    report_id: Optional[str]

    # Control flow
    current_node: str
    error: Optional[str]
    retry_count: int
