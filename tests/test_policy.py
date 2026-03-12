"""Tests for policy engine - condition evaluation, priority ordering, edge cases."""

import pytest

from app.policy.engine import PolicyEngine
from app.policy.schemas import PolicyCondition, PolicyDecision


# --- Unit tests for condition evaluation ---

class TestPolicyConditions:
    def setup_method(self):
        self.engine = PolicyEngine()

    def test_eq_operator(self):
        cond = PolicyCondition(field="severity", operator="eq", value="high")
        assert self.engine._evaluate_condition(cond, {"severity": "high"}) is True
        assert self.engine._evaluate_condition(cond, {"severity": "low"}) is False

    def test_neq_operator(self):
        cond = PolicyCondition(field="severity", operator="neq", value="low")
        assert self.engine._evaluate_condition(cond, {"severity": "high"}) is True
        assert self.engine._evaluate_condition(cond, {"severity": "low"}) is False

    def test_in_operator(self):
        cond = PolicyCondition(field="severity", operator="in", value=["high", "critical"])
        assert self.engine._evaluate_condition(cond, {"severity": "high"}) is True
        assert self.engine._evaluate_condition(cond, {"severity": "critical"}) is True
        assert self.engine._evaluate_condition(cond, {"severity": "low"}) is False

    def test_gt_operator(self):
        cond = PolicyCondition(field="confidence", operator="gt", value=0.5)
        assert self.engine._evaluate_condition(cond, {"confidence": 0.8}) is True
        assert self.engine._evaluate_condition(cond, {"confidence": 0.3}) is False

    def test_lt_operator(self):
        cond = PolicyCondition(field="confidence", operator="lt", value=0.5)
        assert self.engine._evaluate_condition(cond, {"confidence": 0.3}) is True
        assert self.engine._evaluate_condition(cond, {"confidence": 0.8}) is False

    def test_contains_operator_string(self):
        cond = PolicyCondition(field="root_cause", operator="contains", value="payment")
        assert self.engine._evaluate_condition(
            cond, {"root_cause": "payment service timeout"}
        ) is True
        assert self.engine._evaluate_condition(
            cond, {"root_cause": "database error"}
        ) is False

    def test_contains_operator_list(self):
        cond = PolicyCondition(field="components", operator="contains", value="api")
        assert self.engine._evaluate_condition(
            cond, {"components": ["api", "web"]}
        ) is True
        assert self.engine._evaluate_condition(
            cond, {"components": ["web", "worker"]}
        ) is False

    def test_unknown_operator(self):
        cond = PolicyCondition(field="severity", operator="regex", value=".*")
        assert self.engine._evaluate_condition(cond, {"severity": "high"}) is False

    def test_missing_field(self):
        cond = PolicyCondition(field="nonexistent", operator="eq", value="test")
        assert self.engine._evaluate_condition(cond, {"severity": "high"}) is False


# --- Nested field access ---

class TestNestedFieldAccess:
    def test_dot_path_access(self):
        data = {"remediation": {"involves_production": True}}
        assert PolicyEngine._get_nested_value(data, "remediation.involves_production") is True

    def test_deep_nested(self):
        data = {"a": {"b": {"c": "deep"}}}
        assert PolicyEngine._get_nested_value(data, "a.b.c") == "deep"

    def test_missing_path(self):
        data = {"a": {"b": 1}}
        assert PolicyEngine._get_nested_value(data, "a.c") is None

    def test_top_level(self):
        data = {"severity": "high"}
        assert PolicyEngine._get_nested_value(data, "severity") == "high"


# --- AND logic ---

class TestConditionCombination:
    def setup_method(self):
        self.engine = PolicyEngine()

    def test_all_conditions_match(self):
        conditions = [
            {"field": "severity", "operator": "eq", "value": "high"},
            {"field": "failure_category", "operator": "eq", "value": "test"},
        ]
        context = {"severity": "high", "failure_category": "test"}
        assert self.engine._all_conditions_match(conditions, context) is True

    def test_partial_match_fails(self):
        conditions = [
            {"field": "severity", "operator": "eq", "value": "high"},
            {"field": "failure_category", "operator": "eq", "value": "test"},
        ]
        context = {"severity": "high", "failure_category": "build"}
        assert self.engine._all_conditions_match(conditions, context) is False

    def test_empty_conditions_match_everything(self):
        assert self.engine._all_conditions_match([], {"anything": True}) is True


# --- Async evaluation with DB ---

@pytest.mark.asyncio
async def test_evaluate_no_session():
    engine = PolicyEngine()
    result = await engine.evaluate({"severity": "high"})
    assert result.action == "require_approval"
    assert "No database session" in result.explanation


@pytest.mark.asyncio
async def test_evaluate_no_policies(db_session):
    engine = PolicyEngine(db_session)
    result = await engine.evaluate({"severity": "high"}, db_session=db_session)
    assert result.action == "require_approval"
    assert "No active policies" in result.explanation


@pytest.mark.asyncio
async def test_evaluate_matches_first_priority(db_session):
    from app.models.policy import Policy

    # Create two policies - lower priority number = higher priority
    policy1 = Policy(
        name="High priority block",
        priority=1,
        conditions={"conditions": [{"field": "severity", "operator": "eq", "value": "critical"}]},
        action="block",
    )
    policy2 = Policy(
        name="Low priority approve",
        priority=100,
        conditions={"conditions": [{"field": "severity", "operator": "eq", "value": "critical"}]},
        action="auto_approve",
    )
    db_session.add(policy1)
    db_session.add(policy2)
    await db_session.commit()

    engine = PolicyEngine()
    result = await engine.evaluate({"severity": "critical"}, db_session=db_session)
    assert result.action == "block"
    assert result.matched_policy_name == "High priority block"


@pytest.mark.asyncio
async def test_evaluate_skips_non_matching(db_session):
    from app.models.policy import Policy

    policy = Policy(
        name="Only for low",
        priority=1,
        conditions={"conditions": [{"field": "severity", "operator": "eq", "value": "low"}]},
        action="auto_approve",
    )
    db_session.add(policy)
    await db_session.commit()

    engine = PolicyEngine()
    result = await engine.evaluate({"severity": "high"}, db_session=db_session)
    # No match -> default to require_approval
    assert result.action == "require_approval"
    assert "No matching policy" in result.explanation
