import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent.contracts import ModelResponse, ProviderError, ProviderMessage
from app.agent.evidence_review import action_identity, review_evidence
from app.agent.slim_orchestrator import SlimToolProposal


@pytest.mark.parametrize("repair_succeeds", [True, False])
def test_review_repairs_a_conflicting_decision_only_once(repair_succeeds):
    action = {
        "name": "run_eda_analysis",
        "arguments": {"dataset_id": 1, "file_id": 1, "analysis_type": "bivariate",
                      "selected_columns": ["Sales", "Region"]},
    }
    conflict = {"decision": "limited", "assessment": "insufficient", "reason": "Need group evidence.", "tool": action}
    replacement = {**conflict, "decision": "investigate"} if repair_succeeds else conflict

    def completion(body):
        return SimpleNamespace(response=ModelResponse(
            ProviderMessage(role="assistant", content=json.dumps(body)), "stop",
        ))

    complete = Mock(side_effect=[completion(conflict), completion(replacement)])
    router = SimpleNamespace(complete=complete, model_for=lambda _: "qwen3:8b")
    args = dict(workflow_id="a" * 32, objective="Compare sales by region.", observations=[], schemas=[])
    if repair_succeeds:
        decision, _ = review_evidence(router, **args)
        assert decision.decision == "investigate"
        assert decision.tool.arguments["selected_columns"] == ["Sales", "Region"]
    else:
        with pytest.raises(ProviderError) as error:
            review_evidence(router, **args)
        assert error.value.code == "invalid_evidence_review"
    assert complete.call_count == 2
    assert "No proposed action was executed" in complete.call_args.args[1].messages[-1].content


def test_review_action_identity_detects_reordered_equivalent_eda():
    initial = SlimToolProposal(name="run_eda_analysis", arguments={
        "analysis_type": "bivariate", "dataset_id": 1, "file_id": 1, "table_index": 0,
        "selected_columns": ["Sales", "Region"], "percentiles": None,
    })
    same = initial.model_copy(update={"arguments": {
        **initial.arguments, "selected_columns": ["Region", "Sales"], "percentiles": [25.0, 50.0, 75.0],
    }})
    assert action_identity(initial) == action_identity(same)
