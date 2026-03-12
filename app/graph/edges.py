"""Conditional edge functions for the investigation graph."""

from __future__ import annotations


def should_request_approval(state: dict) -> str:
    """After remediation, decide whether to go to approval gate or report."""
    if state.get("requires_approval", False):
        return "approval_gate"
    return "report_generator"


def after_approval(state: dict) -> str:
    """After approval gate, check decision."""
    if state.get("approval_status") == "approved":
        return "report_generator"
    if state.get("approval_status") == "rejected":
        return "__end__"
    # If still pending (shouldn't happen after resume), end
    return "__end__"
