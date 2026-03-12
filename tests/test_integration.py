"""Integration tests - end-to-end workflow execution."""

import uuid

import pytest

from app.evidence.collector import EvidenceCollector
from app.policy.engine import PolicyEngine


@pytest.mark.asyncio
async def test_full_workflow_api_lifecycle(api_client, sample_trigger_payload):
    """Test the full API lifecycle: create workflow -> check status -> list evidence."""
    # 1. Trigger workflow
    create_resp = await api_client.post(
        "/api/v1/workflows",
        json={"workflow_type": "cicd_investigation", "trigger_payload": sample_trigger_payload},
    )
    assert create_resp.status_code == 201
    run = create_resp.json()
    run_id = run["id"]

    # 2. Check workflow status
    status_resp = await api_client.get(f"/api/v1/workflows/{run_id}")
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "pending"

    # 3. List workflows
    list_resp = await api_client.get("/api/v1/workflows")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] >= 1

    # 4. Check evidence (empty initially)
    evidence_resp = await api_client.get(f"/api/v1/workflows/{run_id}/evidence")
    assert evidence_resp.status_code == 200
    assert evidence_resp.json() == []


@pytest.mark.asyncio
async def test_policy_driven_workflow_decision(db_session):
    """Test that policy engine correctly routes workflow decisions."""
    from app.models.policy import Policy

    # Seed policies
    policies = [
        Policy(
            name="Auto-approve low",
            priority=10,
            conditions={"conditions": [{"field": "severity", "operator": "eq", "value": "low"}]},
            action="auto_approve",
        ),
        Policy(
            name="Block critical production",
            priority=1,
            conditions={"conditions": [
                {"field": "severity", "operator": "eq", "value": "critical"},
                {"field": "remediation.involves_production", "operator": "eq", "value": True},
            ]},
            action="block",
        ),
        Policy(
            name="Require approval for high",
            priority=20,
            conditions={"conditions": [
                {"field": "severity", "operator": "in", "value": ["high", "critical"]},
            ]},
            action="require_approval",
        ),
    ]
    for p in policies:
        db_session.add(p)
    await db_session.commit()

    engine = PolicyEngine()

    # Low severity -> auto_approve
    result = await engine.evaluate({"severity": "low"}, db_session)
    assert result.action == "auto_approve"

    # Critical + production -> block (priority 1)
    result = await engine.evaluate(
        {"severity": "critical", "remediation": {"involves_production": True}},
        db_session,
    )
    assert result.action == "block"

    # High severity -> require_approval
    result = await engine.evaluate({"severity": "high"}, db_session)
    assert result.action == "require_approval"

    # Medium severity -> no match -> default require_approval
    result = await engine.evaluate({"severity": "medium"}, db_session)
    assert result.action == "require_approval"
    assert "No matching policy" in result.explanation


@pytest.mark.asyncio
async def test_evidence_collection_through_investigation(db_session, mock_mcp_client, mock_llm):
    """Test that graph nodes correctly collect evidence."""
    from app.graph.nodes.triage import triage_failure
    from app.graph.nodes.log_analysis import analyze_ci_logs

    run_id = str(uuid.uuid4())
    state = {
        "repo": "acme/service",
        "branch": "main",
        "build_id": "build-999",
        "failure_type": "test_failure",
        "workflow_run_id": run_id,
        "messages": [],
        "severity": "",
        "failure_category": "",
        "evidence": [],
    }

    # Run triage
    triage_result = await triage_failure(state, mcp_client=mock_mcp_client, llm=mock_llm)
    assert len(triage_result["evidence"]) > 0

    # Store evidence
    collector = EvidenceCollector(db_session)
    for ev in triage_result["evidence"]:
        await collector.collect(
            run_id, ev["type"], ev["source"], ev["content"]
        )

    # Run log analysis
    state.update(triage_result)
    log_result = await analyze_ci_logs(state, mcp_client=mock_mcp_client, llm=mock_llm)
    for ev in log_result["evidence"]:
        await collector.collect(
            run_id, ev["type"], ev["source"], ev["content"]
        )

    # Verify evidence was persisted
    all_evidence = await collector.get_evidence(run_id)
    assert len(all_evidence) >= 2

    summary = await collector.get_summary(run_id)
    assert len(summary) >= 2


@pytest.mark.asyncio
async def test_approval_api_lifecycle(api_client, db_session, sample_trigger_payload):
    """Test the approval workflow via API."""
    # 1. Create a workflow
    create_resp = await api_client.post(
        "/api/v1/workflows",
        json={"workflow_type": "cicd_investigation", "trigger_payload": sample_trigger_payload},
    )
    run_id = create_resp.json()["id"]

    # 2. Manually create an approval request
    from app.models.approval import ApprovalRequest

    approval = ApprovalRequest(
        workflow_run_id=uuid.UUID(run_id),
        action_description="Execute remediation steps",
        risk_level="high",
    )
    db_session.add(approval)
    await db_session.commit()
    await db_session.refresh(approval)

    # 3. List pending approvals
    list_resp = await api_client.get("/api/v1/approvals?status=pending")
    assert list_resp.status_code == 200
    approvals = list_resp.json()
    assert len(approvals) >= 1

    # 4. Approve it
    approve_resp = await api_client.post(
        f"/api/v1/approvals/{approval.id}/decide",
        json={"decision": "approved", "reviewer_notes": "Looks good"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"
    assert approve_resp.json()["reviewer_notes"] == "Looks good"

    # 5. Can't approve again
    double_resp = await api_client.post(
        f"/api/v1/approvals/{approval.id}/decide",
        json={"decision": "rejected"},
    )
    assert double_resp.status_code == 400


@pytest.mark.asyncio
async def test_graph_node_pipeline(mock_mcp_client, mock_llm, sample_workflow_state):
    """Test running nodes in sequence to simulate the full pipeline."""
    from app.graph.nodes.triage import triage_failure
    from app.graph.nodes.log_analysis import analyze_ci_logs
    from app.graph.nodes.code_review import review_recent_code
    from app.graph.nodes.root_cause import synthesize_root_cause

    # Run triage
    result = await triage_failure(sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm)
    sample_workflow_state.update({k: v for k, v in result.items() if k != "messages"})
    if "evidence" in result:
        sample_workflow_state["evidence"] = sample_workflow_state.get("evidence", []) + result["evidence"]

    # Run log analysis
    result = await analyze_ci_logs(sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm)
    sample_workflow_state.update({k: v for k, v in result.items() if k not in ("messages", "evidence")})
    if "evidence" in result:
        sample_workflow_state["evidence"] = sample_workflow_state.get("evidence", []) + result["evidence"]

    # Run code review
    result = await review_recent_code(sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm)
    sample_workflow_state.update({k: v for k, v in result.items() if k not in ("messages", "evidence")})

    # Run root cause
    result = await synthesize_root_cause(sample_workflow_state, llm=mock_llm)

    # Verify we got a root cause
    assert result["root_cause"] is not None
    assert result["confidence_score"] > 0
    assert "affected_components" in result
