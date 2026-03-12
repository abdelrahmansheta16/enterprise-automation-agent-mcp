"""Code Review node - analyzes recent commits for correlation with failure."""

from __future__ import annotations

import json
import logging

from langchain_core.messages import AIMessage

logger = logging.getLogger(__name__)


async def review_recent_code(state: dict, mcp_client, llm) -> dict:
    """Fetch recent commits and diffs, correlate with failure."""
    repo = state["repo"]
    branch = state["branch"]

    # Fetch recent commits
    commits_data = await mcp_client.execute_tool(
        "get_recent_commits", {"repo": repo, "branch": branch, "limit": 5}
    )

    # Parse commits to get SHAs for diffs
    try:
        commits = json.loads(commits_data)
    except (json.JSONDecodeError, TypeError):
        commits = []

    # Fetch diffs for top 2 commits
    diffs = []
    for commit in commits[:2]:
        sha = commit.get("sha", "")
        if sha:
            diff = await mcp_client.execute_tool(
                "get_commit_diff", {"repo": repo, "commit_sha": sha}
            )
            diffs.append({"sha": sha, "message": commit.get("message", ""), "diff": diff})

    prompt = f"""Analyze recent code changes and correlate with this CI/CD failure.

Failure context:
- Category: {state.get('failure_category', 'unknown')}
- CI analysis: {json.dumps(state.get('ci_logs_analysis', {}), default=str)[:1000]}

Recent commits:
{commits_data[:2000]}

Recent diffs:
{json.dumps(diffs, default=str)[:3000]}

Respond in JSON format:
{{
    "suspect_commits": [
        {{"sha": "abc", "message": "...", "relevance": "high|medium|low", "reason": "..."}}
    ],
    "code_changes_related": true/false,
    "analysis": "description of how code changes relate to failure",
    "affected_files": ["file1.py", "file2.py"]
}}"""

    response = await llm.ainvoke(prompt)
    response_text = response.content if hasattr(response, "content") else str(response)

    try:
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            analysis = json.loads(response_text[json_start:json_end])
        else:
            analysis = {"analysis": response_text[:300], "code_changes_related": False}
    except json.JSONDecodeError:
        analysis = {"analysis": response_text[:300], "code_changes_related": False}

    evidence = [
        {
            "type": "recent_commits",
            "source": "github/get_recent_commits",
            "content": commits_data[:2000],
        }
    ]
    for d in diffs:
        evidence.append({
            "type": "commit_diff",
            "source": f"github/get_commit_diff/{d['sha']}",
            "content": d["diff"][:1500],
        })

    affected = analysis.get("affected_files", [])

    return {
        "code_review_analysis": analysis,
        "evidence": evidence,
        "affected_components": affected,
        "messages": [AIMessage(content=f"Code review: {analysis.get('analysis', 'Review complete')[:200]}")],
        "current_node": "code_review",
    }
