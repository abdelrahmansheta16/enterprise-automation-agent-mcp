"""Evidence collector - stores and retrieves evidence for workflow runs."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evidence import Evidence

logger = logging.getLogger(__name__)


class EvidenceCollector:
    """Collects and stores evidence for workflow investigations."""

    def __init__(self, db_session: AsyncSession):
        self._session = db_session

    async def collect(
        self,
        workflow_run_id: str,
        evidence_type: str,
        source: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> Evidence:
        """Store a piece of evidence."""
        evidence = Evidence(
            workflow_run_id=UUID(workflow_run_id),
            evidence_type=evidence_type,
            source=source,
            content=content[:10000],  # Truncate very large content
            metadata_=metadata,
        )
        self._session.add(evidence)
        await self._session.commit()
        await self._session.refresh(evidence)
        return evidence

    async def collect_batch(
        self,
        workflow_run_id: str,
        items: list[dict[str, Any]],
    ) -> list[Evidence]:
        """Store multiple evidence items at once."""
        records = []
        for item in items:
            evidence = Evidence(
                workflow_run_id=UUID(workflow_run_id),
                evidence_type=item.get("type", "unknown"),
                source=item.get("source", "unknown"),
                content=item.get("content", "")[:10000],
                metadata_=item.get("metadata"),
            )
            self._session.add(evidence)
            records.append(evidence)
        await self._session.commit()
        return records

    async def get_evidence(
        self,
        workflow_run_id: str,
        evidence_type: str | None = None,
    ) -> list[Evidence]:
        """Retrieve evidence for a workflow run."""
        query = select(Evidence).where(
            Evidence.workflow_run_id == UUID(workflow_run_id)
        )
        if evidence_type:
            query = query.where(Evidence.evidence_type == evidence_type)
        query = query.order_by(Evidence.created_at)
        result = await self._session.execute(query)
        return list(result.scalars().all())

    async def get_summary(self, workflow_run_id: str) -> list[dict]:
        """Get a summary of all evidence for a workflow run."""
        evidence_list = await self.get_evidence(workflow_run_id)
        return [
            {
                "id": str(ev.id),
                "type": ev.evidence_type,
                "source": ev.source,
                "preview": ev.content[:200] if ev.content else "",
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in evidence_list
        ]
