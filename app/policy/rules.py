"""Default seed policies for the system."""

DEFAULT_POLICIES = [
    {
        "name": "Auto-approve low severity investigations",
        "description": "Low severity failures can be investigated and reported without approval",
        "priority": 10,
        "conditions": {
            "conditions": [
                {"field": "severity", "operator": "eq", "value": "low"},
            ]
        },
        "action": "auto_approve",
    },
    {
        "name": "Block unauthorized production changes",
        "description": "Critical severity with production impact must not proceed without approval",
        "priority": 1,
        "conditions": {
            "conditions": [
                {"field": "severity", "operator": "eq", "value": "critical"},
                {"field": "remediation.involves_production", "operator": "eq", "value": True},
            ]
        },
        "action": "require_approval",
    },
    {
        "name": "Require approval for high severity",
        "description": "High and critical severity issues require human approval before remediation",
        "priority": 20,
        "conditions": {
            "conditions": [
                {"field": "severity", "operator": "in", "value": ["high", "critical"]},
            ]
        },
        "action": "require_approval",
    },
    {
        "name": "Auto-approve medium severity test failures",
        "description": "Medium severity test failures can proceed without approval",
        "priority": 15,
        "conditions": {
            "conditions": [
                {"field": "severity", "operator": "eq", "value": "medium"},
                {"field": "failure_category", "operator": "eq", "value": "test"},
            ]
        },
        "action": "auto_approve",
    },
]
