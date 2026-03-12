"""Graph Builder - constructs and compiles the LangGraph investigation workflow."""

from __future__ import annotations

from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.graph.edges import after_approval, should_request_approval
from app.graph.nodes.approval_gate import request_approval
from app.graph.nodes.code_review import review_recent_code
from app.graph.nodes.environment_check import check_environment
from app.graph.nodes.log_analysis import analyze_ci_logs
from app.graph.nodes.notify import send_notification
from app.graph.nodes.remediation import suggest_remediation
from app.graph.nodes.report_generator import generate_report
from app.graph.nodes.root_cause import synthesize_root_cause
from app.graph.nodes.triage import triage_failure
from app.graph.state import InvestigationState


def build_investigation_graph(
    mcp_client: Any,
    llm: Any,
    db_session: Any = None,
    policy_engine: Any = None,
) -> StateGraph:
    """Build the CI/CD failure investigation graph.

    Args:
        mcp_client: MCPClientManager instance for tool execution
        llm: LangChain LLM instance (e.g., ChatAnthropic)
        db_session: Optional async DB session for persistence
        policy_engine: Optional PolicyEngine for approval decisions
    """
    graph = StateGraph(InvestigationState)

    # Bind dependencies to nodes via partial
    graph.add_node("triage", partial(triage_failure, mcp_client=mcp_client, llm=llm))
    graph.add_node("log_analysis", partial(analyze_ci_logs, mcp_client=mcp_client, llm=llm))
    graph.add_node("code_review", partial(review_recent_code, mcp_client=mcp_client, llm=llm))
    graph.add_node("environment_check", partial(check_environment, mcp_client=mcp_client, llm=llm))
    graph.add_node("root_cause", partial(synthesize_root_cause, llm=llm))
    graph.add_node(
        "remediation",
        partial(suggest_remediation, mcp_client=mcp_client, llm=llm, policy_engine=policy_engine),
    )
    graph.add_node("approval_gate", partial(request_approval, db_session=db_session))
    graph.add_node("report_generator", partial(generate_report, llm=llm, db_session=db_session))
    graph.add_node("notify", partial(send_notification, mcp_client=mcp_client))

    # Linear investigation pipeline
    graph.add_edge(START, "triage")
    graph.add_edge("triage", "log_analysis")
    graph.add_edge("log_analysis", "code_review")
    graph.add_edge("code_review", "environment_check")
    graph.add_edge("environment_check", "root_cause")
    graph.add_edge("root_cause", "remediation")

    # Conditional: does remediation require approval?
    graph.add_conditional_edges(
        "remediation",
        should_request_approval,
        {
            "approval_gate": "approval_gate",
            "report_generator": "report_generator",
        },
    )

    # After approval gate, check decision
    graph.add_conditional_edges(
        "approval_gate",
        after_approval,
        {
            "report_generator": "report_generator",
            END: END,
        },
    )

    # Report -> Notify -> End
    graph.add_edge("report_generator", "notify")
    graph.add_edge("notify", END)

    return graph


def compile_investigation_graph(
    mcp_client: Any,
    llm: Any,
    db_session: Any = None,
    policy_engine: Any = None,
    checkpointer: Any = None,
):
    """Build and compile the investigation graph, optionally with checkpointer."""
    graph = build_investigation_graph(mcp_client, llm, db_session, policy_engine)

    compile_kwargs = {}
    if checkpointer:
        compile_kwargs["checkpointer"] = checkpointer
    compile_kwargs["interrupt_before"] = ["approval_gate"]

    return graph.compile(**compile_kwargs)
