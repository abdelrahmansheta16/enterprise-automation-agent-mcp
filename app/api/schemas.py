from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel


# --- Health ---
class HealthResponse(BaseModel):
    status: str = "ok"


# --- Workflow schemas ---
class WorkflowTriggerRequest(BaseModel):
    workflow_type: str = "cicd_investigation"
    trigger_payload: Dict[str, Any]


class WorkflowRunResponse(BaseModel):
    id: UUID
    workflow_type: str
    status: str
    current_node: Optional[str] = None
    trigger_payload: Dict[str, Any]
    result_summary: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class WorkflowListResponse(BaseModel):
    total: int
    runs: List[WorkflowRunResponse]


# --- Approval schemas ---
class ApprovalDecisionRequest(BaseModel):
    decision: str  # "approved" or "rejected"
    reviewer_notes: Optional[str] = None


class ApprovalResponse(BaseModel):
    id: UUID
    workflow_run_id: UUID
    action_description: str
    risk_level: str
    policy_evaluation: Optional[Dict[str, Any]] = None
    status: str
    reviewer_notes: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# --- MCP Server schemas ---
class MCPServerCreateRequest(BaseModel):
    name: str
    transport_type: str = "stdio"
    command: Optional[str] = None
    url: Optional[str] = None
    args: Optional[List[str]] = None
    env_vars: Optional[Dict[str, str]] = None


class MCPServerResponse(BaseModel):
    id: UUID
    name: str
    transport_type: str
    is_active: bool
    capabilities: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ToolInfo(BaseModel):
    name: str
    description: Optional[str] = None
    server_name: str
    input_schema: Optional[Dict[str, Any]] = None


class ToolListResponse(BaseModel):
    total: int
    tools: List[ToolInfo]


# --- Evidence schemas ---
class EvidenceResponse(BaseModel):
    id: UUID
    workflow_run_id: UUID
    evidence_type: str
    source: str
    content: str
    metadata_: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Report schemas ---
class ReportResponse(BaseModel):
    id: UUID
    workflow_run_id: UUID
    title: str
    root_cause: str
    confidence_score: float
    affected_components: Optional[List[str]] = None
    remediation_steps: Optional[List[Dict[str, Any]]] = None
    evidence_summary: Optional[List[Dict[str, Any]]] = None
    full_report_markdown: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Policy schemas ---
class PolicyCreateRequest(BaseModel):
    name: str
    description: Optional[str] = None
    priority: int = 100
    conditions: Dict[str, Any]
    action: str  # require_approval, auto_approve, block
    scope: Optional[Dict[str, Any]] = None


class PolicyResponse(BaseModel):
    id: UUID
    name: str
    description: Optional[str] = None
    is_active: bool
    priority: int
    conditions: Dict[str, Any]
    action: str
    scope: Optional[Dict[str, Any]] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# --- Model Info ---
class ModelInfoResponse(BaseModel):
    api_version: str
    workflow_types: List[str]
    mcp_servers_count: int
    otel_enabled: bool
