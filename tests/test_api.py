"""Tests for FastAPI endpoints - health, workflows, approvals, policies, reports."""

import pytest


@pytest.mark.asyncio
async def test_health(api_client):
    response = await api_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


# --- Workflow endpoints ---

@pytest.mark.asyncio
async def test_create_workflow(api_client, sample_trigger_payload):
    response = await api_client.post(
        "/api/v1/workflows",
        json={
            "workflow_type": "cicd_investigation",
            "trigger_payload": sample_trigger_payload,
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["workflow_type"] == "cicd_investigation"
    assert data["status"] == "pending"
    assert data["trigger_payload"]["build_id"] == "build-1234"
    assert "id" in data


@pytest.mark.asyncio
async def test_list_workflows(api_client, sample_trigger_payload):
    # Create two workflows
    await api_client.post(
        "/api/v1/workflows",
        json={"workflow_type": "cicd_investigation", "trigger_payload": sample_trigger_payload},
    )
    await api_client.post(
        "/api/v1/workflows",
        json={"workflow_type": "cicd_investigation", "trigger_payload": sample_trigger_payload},
    )

    response = await api_client.get("/api/v1/workflows")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 2
    assert len(data["runs"]) == 2


@pytest.mark.asyncio
async def test_get_workflow_detail(api_client, sample_trigger_payload):
    create_resp = await api_client.post(
        "/api/v1/workflows",
        json={"workflow_type": "cicd_investigation", "trigger_payload": sample_trigger_payload},
    )
    run_id = create_resp.json()["id"]

    response = await api_client.get(f"/api/v1/workflows/{run_id}")
    assert response.status_code == 200
    assert response.json()["id"] == run_id


@pytest.mark.asyncio
async def test_get_workflow_not_found(api_client):
    response = await api_client.get("/api/v1/workflows/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404


# --- Policy endpoints ---

@pytest.mark.asyncio
async def test_create_policy(api_client):
    response = await api_client.post(
        "/api/v1/policies",
        json={
            "name": "Test Policy",
            "description": "For testing",
            "priority": 10,
            "conditions": {"conditions": [{"field": "severity", "operator": "eq", "value": "high"}]},
            "action": "require_approval",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test Policy"
    assert data["action"] == "require_approval"


@pytest.mark.asyncio
async def test_list_policies(api_client):
    # Create a policy first
    await api_client.post(
        "/api/v1/policies",
        json={
            "name": "List Test Policy",
            "priority": 50,
            "conditions": {"conditions": [{"field": "severity", "operator": "eq", "value": "low"}]},
            "action": "auto_approve",
        },
    )

    response = await api_client.get("/api/v1/policies")
    assert response.status_code == 200
    assert len(response.json()) >= 1


@pytest.mark.asyncio
async def test_update_policy(api_client):
    create_resp = await api_client.post(
        "/api/v1/policies",
        json={
            "name": "Update Test",
            "priority": 50,
            "conditions": {"conditions": [{"field": "severity", "operator": "eq", "value": "low"}]},
            "action": "auto_approve",
        },
    )
    policy_id = create_resp.json()["id"]

    update_resp = await api_client.put(
        f"/api/v1/policies/{policy_id}",
        json={
            "name": "Updated Policy",
            "priority": 10,
            "conditions": {"conditions": [{"field": "severity", "operator": "eq", "value": "high"}]},
            "action": "require_approval",
        },
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["name"] == "Updated Policy"
    assert update_resp.json()["action"] == "require_approval"


@pytest.mark.asyncio
async def test_delete_policy(api_client):
    create_resp = await api_client.post(
        "/api/v1/policies",
        json={
            "name": "Delete Test",
            "priority": 50,
            "conditions": {"conditions": []},
            "action": "block",
        },
    )
    policy_id = create_resp.json()["id"]

    delete_resp = await api_client.delete(f"/api/v1/policies/{policy_id}")
    assert delete_resp.status_code == 204

    get_resp = await api_client.get(f"/api/v1/policies/{policy_id}")
    assert get_resp.status_code == 404


# --- MCP Server endpoints ---

@pytest.mark.asyncio
async def test_register_mcp_server(api_client):
    response = await api_client.post(
        "/api/v1/mcp-servers",
        json={
            "name": "test-github",
            "transport_type": "stdio",
            "command": "python",
            "args": ["server.py"],
        },
    )
    assert response.status_code == 201
    assert response.json()["name"] == "test-github"


@pytest.mark.asyncio
async def test_list_mcp_servers(api_client):
    await api_client.post(
        "/api/v1/mcp-servers",
        json={"name": "server-1", "transport_type": "stdio"},
    )
    response = await api_client.get("/api/v1/mcp-servers")
    assert response.status_code == 200
    assert len(response.json()) >= 1


# --- Tool listing ---

@pytest.mark.asyncio
async def test_list_tools_empty(api_client):
    response = await api_client.get("/api/v1/tools")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 0
    assert data["tools"] == []


# --- Workflow resume endpoint ---


@pytest.mark.asyncio
async def test_resume_workflow_not_awaiting(api_client, sample_trigger_payload):
    """Resume should fail if workflow is not in awaiting_approval state."""
    resp = await api_client.post(
        "/api/v1/workflows",
        json={"workflow_type": "cicd_investigation", "trigger_payload": sample_trigger_payload},
    )
    run_id = resp.json()["id"]

    resume_resp = await api_client.post(f"/api/v1/workflows/{run_id}/resume")
    assert resume_resp.status_code == 400


@pytest.mark.asyncio
async def test_resume_workflow_not_found(api_client):
    resp = await api_client.post(
        "/api/v1/workflows/00000000-0000-0000-0000-000000000000/resume"
    )
    assert resp.status_code == 404


# --- MCP server refresh endpoint ---


@pytest.mark.asyncio
async def test_refresh_mcp_server_not_found(api_client):
    resp = await api_client.post(
        "/api/v1/mcp-servers/00000000-0000-0000-0000-000000000000/refresh"
    )
    assert resp.status_code == 404


# --- Model info endpoint ---


@pytest.mark.asyncio
async def test_model_info(api_client):
    response = await api_client.get("/model-info")
    assert response.status_code == 200
    data = response.json()
    assert "api_version" in data
    assert data["workflow_types"] == ["cicd_investigation"]
    assert data["mcp_servers_count"] == 4  # mock returns 4 servers
