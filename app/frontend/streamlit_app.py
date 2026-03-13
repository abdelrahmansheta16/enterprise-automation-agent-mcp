"""Streamlit frontend dashboard for the Enterprise Automation Agent."""

import json
from datetime import datetime

import requests
import streamlit as st

st.set_page_config(
    page_title="Enterprise Automation Agent",
    layout="wide",
    initial_sidebar_state="expanded",
)

import os

_default_api = os.environ.get("API_BASE_URL", "http://localhost:8000") + "/api/v1"
API_BASE = st.sidebar.text_input("API URL", value=_default_api)

st.sidebar.title("Automation Agent")
page = st.sidebar.radio(
    "Navigate",
    [
        "Overview",
        "Workflow Runs",
        "Pending Approvals",
        "MCP Servers",
        "Policies",
        "Reports",
    ],
)


def api_get(endpoint: str):
    try:
        resp = requests.get(f"{API_BASE}{endpoint}", timeout=10)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


def api_post(endpoint: str, data: dict):
    try:
        resp = requests.post(f"{API_BASE}{endpoint}", json=data, timeout=30)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        st.error(f"API Error: {e}")
        return None


# ─── Overview Page ───────────────────────────────────────────────
if page == "Overview":
    st.title("Enterprise Automation Agent Dashboard")
    st.markdown(
        """
    This system connects to enterprise tools via **Model Context Protocol (MCP)**
    and orchestrates CI/CD failure investigations using **LangGraph**.
    """
    )

    col1, col2, col3 = st.columns(3)

    # Workflow stats
    workflows = api_get("/workflows?limit=100")
    if workflows:
        runs = workflows.get("runs", [])
        col1.metric("Total Workflows", workflows.get("total", 0))
        running = sum(1 for r in runs if r["status"] in ("running", "pending"))
        col2.metric("Active", running)
        awaiting = sum(1 for r in runs if r["status"] == "awaiting_approval")
        col3.metric("Awaiting Approval", awaiting)

        st.subheader("Recent Workflow Runs")
        for run in runs[:5]:
            status_color = {
                "completed": ":green[COMPLETED]",
                "failed": ":red[FAILED]",
                "running": ":blue[RUNNING]",
                "awaiting_approval": ":orange[AWAITING APPROVAL]",
                "pending": ":gray[PENDING]",
                "rejected": ":red[REJECTED]",
            }
            status = status_color.get(run["status"], run["status"])
            st.markdown(
                f"- **{run['id'][:8]}...** | {status} | "
                f"{run['workflow_type']} | {run['created_at'][:19]}"
            )

    # Server status
    servers = api_get("/mcp-servers")
    if servers:
        st.subheader("MCP Server Status")
        for srv in servers:
            status = ":green[Active]" if srv["is_active"] else ":red[Inactive]"
            tool_count = len(srv.get("capabilities", {}).get("tools", [])) if srv.get("capabilities") else 0
            st.markdown(f"- **{srv['name']}** | {status} | {tool_count} tools")


# ─── Workflow Runs Page ──────────────────────────────────────────
elif page == "Workflow Runs":
    st.title("Workflow Runs")

    # Trigger new investigation
    with st.expander("Trigger New Investigation", expanded=False):
        with st.form("trigger_form"):
            repo = st.text_input("Repository", value="acme/payment-service")
            branch = st.text_input("Branch", value="main")
            build_id = st.text_input("Build ID", value="build-1234")
            failure_type = st.selectbox(
                "Failure Type",
                ["test_failure", "build_failure", "deploy_failure"],
            )
            submitted = st.form_submit_button("Trigger Investigation")

            if submitted:
                result = api_post(
                    "/workflows",
                    {
                        "workflow_type": "cicd_investigation",
                        "trigger_payload": {
                            "repo": repo,
                            "branch": branch,
                            "build_id": build_id,
                            "failure_type": failure_type,
                        },
                    },
                )
                if result:
                    st.success(f"Workflow triggered: {result['id']}")

    # List workflows
    status_filter = st.selectbox(
        "Filter by status",
        ["all", "pending", "running", "awaiting_approval", "completed", "failed", "rejected"],
    )
    endpoint = "/workflows"
    if status_filter != "all":
        endpoint += f"?status={status_filter}"

    workflows = api_get(endpoint)
    if workflows:
        for run in workflows.get("runs", []):
            with st.container():
                col1, col2, col3, col4 = st.columns([3, 2, 2, 2])
                col1.write(f"**{run['id'][:8]}...**")
                col2.write(run["status"])
                col3.write(run["workflow_type"])
                col4.write(run["created_at"][:19])

                if st.button("View Details", key=f"view_{run['id']}"):
                    detail = api_get(f"/workflows/{run['id']}")
                    if detail:
                        st.json(detail)

                    evidence = api_get(f"/workflows/{run['id']}/evidence")
                    if evidence:
                        st.subheader("Evidence")
                        for ev in evidence:
                            st.markdown(f"- **{ev['evidence_type']}** from `{ev['source']}`")
                            st.text(ev["content"][:300])
                st.divider()


# ─── Pending Approvals Page ──────────────────────────────────────
elif page == "Pending Approvals":
    st.title("Pending Approvals")

    approvals = api_get("/approvals?status=pending")
    if not approvals:
        st.info("No pending approvals.")
    else:
        for approval in approvals:
            risk_colors = {
                "low": "green",
                "medium": "orange",
                "high": "red",
                "critical": "red",
            }
            color = risk_colors.get(approval["risk_level"], "gray")

            st.markdown(f"### :{color}_circle: Approval {approval['id'][:8]}...")
            st.markdown(f"**Workflow:** {approval['workflow_run_id'][:8]}...")
            st.markdown(f"**Risk Level:** {approval['risk_level'].upper()}")
            st.markdown(f"**Action:** {approval['action_description']}")

            if approval.get("policy_evaluation"):
                st.json(approval["policy_evaluation"])

            col1, col2 = st.columns(2)
            notes = st.text_input("Reviewer notes", key=f"notes_{approval['id']}")

            if col1.button("Approve", key=f"approve_{approval['id']}", type="primary"):
                result = api_post(
                    f"/approvals/{approval['id']}/decide",
                    {"decision": "approved", "reviewer_notes": notes},
                )
                if result:
                    st.success("Approved!")
                    st.rerun()

            if col2.button("Reject", key=f"reject_{approval['id']}"):
                result = api_post(
                    f"/approvals/{approval['id']}/decide",
                    {"decision": "rejected", "reviewer_notes": notes},
                )
                if result:
                    st.warning("Rejected.")
                    st.rerun()

            st.divider()


# ─── MCP Servers Page ────────────────────────────────────────────
elif page == "MCP Servers":
    st.title("MCP Servers")

    servers = api_get("/mcp-servers")
    if servers:
        for srv in servers:
            with st.expander(f"{srv['name']} ({srv['transport_type']})", expanded=False):
                st.markdown(f"**Status:** {'Active' if srv['is_active'] else 'Inactive'}")
                st.markdown(f"**ID:** {srv['id']}")

                if srv.get("capabilities"):
                    tools = srv["capabilities"].get("tools", [])
                    st.markdown(f"**Tools ({len(tools)}):**")
                    for tool in tools:
                        st.markdown(f"- `{tool['name']}`: {tool.get('description', 'N/A')}")
                else:
                    st.info("No capabilities discovered yet.")

    # List all tools
    st.subheader("All Available Tools")
    tools = api_get("/tools")
    if tools:
        st.metric("Total Tools", tools.get("total", 0))
        for tool in tools.get("tools", []):
            st.markdown(f"- **{tool['name']}** ({tool['server_name']}): {tool.get('description', '')}")


# ─── Policies Page ───────────────────────────────────────────────
elif page == "Policies":
    st.title("Policy Management")

    # Create policy form
    with st.expander("Create New Policy", expanded=False):
        with st.form("policy_form"):
            name = st.text_input("Policy Name")
            description = st.text_area("Description")
            priority = st.number_input("Priority (lower = higher)", value=100, min_value=1)
            action = st.selectbox("Action", ["require_approval", "auto_approve", "block"])
            conditions_json = st.text_area(
                "Conditions (JSON)",
                value='{"conditions": [{"field": "severity", "operator": "eq", "value": "high"}]}',
            )
            submitted = st.form_submit_button("Create Policy")

            if submitted and name:
                try:
                    conditions = json.loads(conditions_json)
                    result = api_post(
                        "/policies",
                        {
                            "name": name,
                            "description": description,
                            "priority": priority,
                            "conditions": conditions,
                            "action": action,
                        },
                    )
                    if result:
                        st.success(f"Policy created: {result['name']}")
                except json.JSONDecodeError:
                    st.error("Invalid JSON for conditions")

    # List policies
    policies = api_get("/policies")
    if policies:
        for policy in policies:
            with st.container():
                col1, col2, col3 = st.columns([4, 2, 2])
                col1.write(f"**{policy['name']}**")
                col2.write(f"Priority: {policy['priority']}")
                col3.write(f"Action: {policy['action']}")
                if policy.get("description"):
                    st.caption(policy["description"])
                st.divider()


# ─── Reports Page ────────────────────────────────────────────────
elif page == "Reports":
    st.title("Investigation Reports")

    reports = api_get("/reports")
    if not reports:
        st.info("No reports generated yet.")
    else:
        for report in reports:
            with st.expander(report["title"], expanded=False):
                col1, col2, col3 = st.columns(3)
                col1.metric("Confidence", f"{report['confidence_score']:.0%}")
                col2.write(f"**Root Cause:** {report['root_cause'][:100]}")
                col3.write(f"**Created:** {report['created_at'][:19]}")

                if report.get("affected_components"):
                    st.markdown(
                        "**Affected:** "
                        + ", ".join(report["affected_components"])
                    )

                if report.get("remediation_steps"):
                    st.markdown("**Remediation Steps:**")
                    for step in report["remediation_steps"]:
                        st.markdown(
                            f"- [{step.get('risk_level', 'N/A').upper()}] "
                            f"{step.get('action', 'N/A')}"
                        )

                if report.get("full_report_markdown"):
                    st.markdown("---")
                    st.markdown(report["full_report_markdown"])

                    st.download_button(
                        "Download Markdown",
                        data=report["full_report_markdown"],
                        file_name=f"report_{report['id'][:8]}.md",
                        mime="text/markdown",
                        key=f"dl_{report['id']}",
                    )
