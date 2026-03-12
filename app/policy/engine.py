"""Policy evaluation engine - determines whether actions need approval."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.policy import Policy
from app.policy.schemas import PolicyCondition, PolicyDecision

logger = logging.getLogger(__name__)


class PolicyEngine:
    """Evaluates workflow context against stored policies.

    Policies are loaded from the database, ordered by priority (lower = higher priority).
    First matching policy wins. If no policy matches, defaults to require_approval.
    """

    def __init__(self, db_session: AsyncSession | None = None):
        self._db_session = db_session

    async def evaluate(self, context: dict[str, Any], db_session: AsyncSession | None = None) -> PolicyDecision:
        """Evaluate context against all active policies."""
        session = db_session or self._db_session
        if not session:
            return PolicyDecision(
                action="require_approval",
                explanation="No database session - defaulting to require approval",
            )

        result = await session.execute(
            select(Policy)
            .where(Policy.is_active.is_(True))
            .order_by(Policy.priority)
        )
        policies = result.scalars().all()

        if not policies:
            return PolicyDecision(
                action="require_approval",
                explanation="No active policies found - defaulting to require approval",
            )

        for policy in policies:
            conditions = policy.conditions
            if isinstance(conditions, dict) and "conditions" in conditions:
                condition_list = conditions["conditions"]
            elif isinstance(conditions, list):
                condition_list = conditions
            else:
                continue

            if self._all_conditions_match(condition_list, context):
                return PolicyDecision(
                    action=policy.action,
                    matched_policy_name=policy.name,
                    explanation=f"Matched policy: {policy.name} (priority {policy.priority})",
                )

        return PolicyDecision(
            action="require_approval",
            explanation="No matching policy - defaulting to require approval",
        )

    def evaluate_sync(self, conditions: list[dict], context: dict[str, Any]) -> bool:
        """Synchronous evaluation of a list of conditions against context."""
        return self._all_conditions_match(conditions, context)

    def _all_conditions_match(self, conditions: list[dict], context: dict[str, Any]) -> bool:
        """All conditions must match (AND logic)."""
        for cond_data in conditions:
            cond = PolicyCondition(**cond_data) if isinstance(cond_data, dict) else cond_data
            if not self._evaluate_condition(cond, context):
                return False
        return True

    def _evaluate_condition(self, condition: PolicyCondition, context: dict[str, Any]) -> bool:
        """Evaluate a single condition using dot-path field access."""
        value = self._get_nested_value(context, condition.field)
        if value is None:
            return False

        op = condition.operator
        target = condition.value

        if op == "eq":
            return value == target
        elif op == "neq":
            return value != target
        elif op == "in":
            if isinstance(target, list):
                return value in target
            return False
        elif op == "gt":
            return value > target
        elif op == "lt":
            return value < target
        elif op == "contains":
            if isinstance(value, str):
                return target in value
            if isinstance(value, list):
                return target in value
            return False
        else:
            logger.warning(f"Unknown operator: {op}")
            return False

    @staticmethod
    def _get_nested_value(data: dict, path: str) -> Any:
        """Get value from nested dict using dot-path notation."""
        keys = path.split(".")
        current = data
        for key in keys:
            if isinstance(current, dict):
                current = current.get(key)
            else:
                return None
            if current is None:
                return None
        return current
