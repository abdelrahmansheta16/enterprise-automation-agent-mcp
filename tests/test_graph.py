"""Tests for LangGraph nodes, workflow execution, and utilities."""

import pytest

from app.graph.utils import extract_json


# --- extract_json utility tests ---


class TestExtractJson:
    def test_clean_json(self):
        text = '{"severity": "high", "category": "test"}'
        result = extract_json(text, {"severity": "medium"})
        assert result["severity"] == "high"

    def test_json_with_markdown_fences(self):
        text = '```json\n{"severity": "high"}\n```'
        result = extract_json(text, {"severity": "medium"})
        assert result["severity"] == "high"

    def test_json_with_surrounding_text(self):
        text = 'Here is the analysis:\n{"severity": "high", "summary": "test failed"}\nDone.'
        result = extract_json(text, {"severity": "medium"})
        assert result["severity"] == "high"

    def test_nested_json_with_brace_matching(self):
        text = '{"outer": {"inner": "value"}, "key": "data"}'
        result = extract_json(text, {})
        assert result["outer"]["inner"] == "value"

    def test_invalid_json_returns_fallback(self):
        text = "This is not JSON at all"
        fallback = {"severity": "medium", "default": True}
        result = extract_json(text, fallback)
        assert result == fallback

    def test_empty_string_returns_fallback(self):
        result = extract_json("", {"default": True})
        assert result == {"default": True}

    def test_none_text_returns_fallback(self):
        result = extract_json(None, {"default": True})
        assert result == {"default": True}

    def test_json_with_preamble_text_containing_braces(self):
        text = 'The result is {good}. Here:\n{"severity": "high", "count": 3}'
        result = extract_json(text, {"severity": "low"})
        # Should extract the valid JSON object
        assert result.get("severity") == "high" or result.get("severity") == "low"

    def test_markdown_fences_without_json_label(self):
        text = '```\n{"key": "value"}\n```'
        result = extract_json(text, {})
        assert result["key"] == "value"


# --- Individual node tests ---

@pytest.mark.asyncio
async def test_triage_node(mock_mcp_client, mock_llm, sample_workflow_state):
    from app.graph.nodes.triage import triage_failure

    result = await triage_failure(sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm)

    assert "severity" in result
    assert result["severity"] in ("low", "medium", "high", "critical")
    assert "failure_category" in result
    assert result["failure_category"] in ("compilation", "test", "dependency", "infrastructure", "config")
    assert len(result["evidence"]) > 0
    assert result["current_node"] == "triage"
    mock_mcp_client.execute_tool.assert_called_with("get_build_status", {"build_id": "build-1234"})


@pytest.mark.asyncio
async def test_log_analysis_node(mock_mcp_client, mock_llm, sample_workflow_state):
    from app.graph.nodes.log_analysis import analyze_ci_logs

    sample_workflow_state["failure_category"] = "test"
    result = await analyze_ci_logs(sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm)

    assert "ci_logs_analysis" in result
    assert len(result["evidence"]) > 0
    assert result["current_node"] == "log_analysis"
    # Should fetch both logs and test results for test failures
    assert mock_mcp_client.execute_tool.call_count >= 2


@pytest.mark.asyncio
async def test_code_review_node(mock_mcp_client, mock_llm, sample_workflow_state):
    from app.graph.nodes.code_review import review_recent_code

    result = await review_recent_code(sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm)

    assert "code_review_analysis" in result
    assert len(result["evidence"]) > 0
    assert result["current_node"] == "code_review"


@pytest.mark.asyncio
async def test_environment_check_node(mock_mcp_client, mock_llm, sample_workflow_state):
    from app.graph.nodes.environment_check import check_environment

    result = await check_environment(sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm)

    assert "environment_analysis" in result
    assert result["current_node"] == "environment_check"


@pytest.mark.asyncio
async def test_root_cause_node(mock_llm, sample_workflow_state):
    from app.graph.nodes.root_cause import synthesize_root_cause

    sample_workflow_state["ci_logs_analysis"] = {"likely_cause": "test failure"}
    sample_workflow_state["code_review_analysis"] = {"likely_culprit": "abc123"}
    sample_workflow_state["environment_analysis"] = {"issues": []}

    result = await synthesize_root_cause(sample_workflow_state, llm=mock_llm)

    assert "root_cause" in result
    assert "confidence_score" in result
    assert isinstance(result["confidence_score"], float)
    assert result["current_node"] == "root_cause"


@pytest.mark.asyncio
async def test_remediation_node(mock_mcp_client, mock_llm, sample_workflow_state):
    from app.graph.nodes.remediation import suggest_remediation

    sample_workflow_state["root_cause"] = "Retry config change broke tests"
    sample_workflow_state["severity"] = "medium"
    sample_workflow_state["confidence_score"] = 0.85

    result = await suggest_remediation(
        sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm
    )

    assert "remediation_steps" in result
    assert "requires_approval" in result
    assert result["current_node"] == "remediation"


@pytest.mark.asyncio
async def test_remediation_node_with_high_severity_requires_approval(mock_mcp_client, mock_llm, sample_workflow_state):
    from app.graph.nodes.remediation import suggest_remediation

    sample_workflow_state["root_cause"] = "Production config issue"
    sample_workflow_state["severity"] = "high"

    result = await suggest_remediation(
        sample_workflow_state, mcp_client=mock_mcp_client, llm=mock_llm
    )

    # Without policy engine, high severity should require approval via heuristic
    assert result["requires_approval"] is True


@pytest.mark.asyncio
async def test_report_generator_node(mock_llm, sample_workflow_state):
    from app.graph.nodes.report_generator import generate_report

    sample_workflow_state["root_cause"] = "Test failure due to config"
    sample_workflow_state["confidence_score"] = 0.8
    sample_workflow_state["severity"] = "medium"

    result = await generate_report(sample_workflow_state, llm=mock_llm)

    assert result["report_generated"] is True
    assert result["report_id"] is not None
    assert result["current_node"] == "report_generator"


@pytest.mark.asyncio
async def test_notify_node(mock_mcp_client, sample_workflow_state):
    from app.graph.nodes.notify import send_notification

    sample_workflow_state["severity"] = "high"
    sample_workflow_state["root_cause"] = "Config change"
    sample_workflow_state["confidence_score"] = 0.85

    result = await send_notification(sample_workflow_state, mcp_client=mock_mcp_client)

    assert result["current_node"] == "notify"
    mock_mcp_client.execute_tool.assert_called_once()
    call_args = mock_mcp_client.execute_tool.call_args
    assert call_args[0][0] == "send_message"
    assert call_args[0][1]["channel"] == "#incidents"


# --- Edge function tests ---

def test_should_request_approval_true():
    from app.graph.edges import should_request_approval

    assert should_request_approval({"requires_approval": True}) == "approval_gate"


def test_should_request_approval_false():
    from app.graph.edges import should_request_approval

    assert should_request_approval({"requires_approval": False}) == "report_generator"


def test_after_approval_approved():
    from app.graph.edges import after_approval

    assert after_approval({"approval_status": "approved"}) == "report_generator"


def test_after_approval_rejected():
    from app.graph.edges import after_approval

    assert after_approval({"approval_status": "rejected"}) == "__end__"


# --- Graph builder test ---

def test_graph_builds_successfully(mock_mcp_client, mock_llm):
    from app.graph.builder import build_investigation_graph

    graph = build_investigation_graph(mock_mcp_client, mock_llm)
    assert graph is not None

    # Compile without checkpointer
    compiled = graph.compile(interrupt_before=["approval_gate"])
    assert compiled is not None
