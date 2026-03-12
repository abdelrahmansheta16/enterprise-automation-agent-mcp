"""Tests for evidence collection and report generation."""

import uuid

import pytest

from app.evidence.collector import EvidenceCollector


@pytest.mark.asyncio
async def test_collect_single_evidence(db_session):
    collector = EvidenceCollector(db_session)
    run_id = str(uuid.uuid4())

    evidence = await collector.collect(
        workflow_run_id=run_id,
        evidence_type="ci_logs",
        source="ci/get_build_logs",
        content="Build failed at step 3",
        metadata={"build_id": "build-1234"},
    )

    assert evidence.id is not None
    assert evidence.evidence_type == "ci_logs"
    assert evidence.source == "ci/get_build_logs"
    assert evidence.content == "Build failed at step 3"


@pytest.mark.asyncio
async def test_collect_batch_evidence(db_session):
    collector = EvidenceCollector(db_session)
    run_id = str(uuid.uuid4())

    items = [
        {"type": "ci_logs", "source": "ci/logs", "content": "Log data"},
        {"type": "commit_diff", "source": "github/diff", "content": "Diff data"},
        {"type": "test_results", "source": "ci/tests", "content": "Test data"},
    ]

    records = await collector.collect_batch(run_id, items)
    assert len(records) == 3


@pytest.mark.asyncio
async def test_get_evidence_by_type(db_session):
    collector = EvidenceCollector(db_session)
    run_id = str(uuid.uuid4())

    await collector.collect(run_id, "ci_logs", "ci/logs", "Log 1")
    await collector.collect(run_id, "commit_diff", "github/diff", "Diff 1")
    await collector.collect(run_id, "ci_logs", "ci/logs", "Log 2")

    logs = await collector.get_evidence(run_id, evidence_type="ci_logs")
    assert len(logs) == 2

    all_evidence = await collector.get_evidence(run_id)
    assert len(all_evidence) == 3


@pytest.mark.asyncio
async def test_get_evidence_summary(db_session):
    collector = EvidenceCollector(db_session)
    run_id = str(uuid.uuid4())

    await collector.collect(run_id, "ci_logs", "ci/logs", "Build failed at step 3")
    await collector.collect(run_id, "commit_diff", "github/diff", "Changed retry.py")

    summary = await collector.get_summary(run_id)
    assert len(summary) == 2
    assert summary[0]["type"] == "ci_logs"
    assert summary[0]["source"] == "ci/logs"
    assert "Build failed" in summary[0]["preview"]


@pytest.mark.asyncio
async def test_content_truncation(db_session):
    collector = EvidenceCollector(db_session)
    run_id = str(uuid.uuid4())

    long_content = "x" * 20000
    evidence = await collector.collect(run_id, "large", "test", long_content)
    assert len(evidence.content) == 10000  # Truncated


@pytest.mark.asyncio
async def test_empty_evidence(db_session):
    collector = EvidenceCollector(db_session)
    run_id = str(uuid.uuid4())

    result = await collector.get_evidence(run_id)
    assert result == []

    summary = await collector.get_summary(run_id)
    assert summary == []
