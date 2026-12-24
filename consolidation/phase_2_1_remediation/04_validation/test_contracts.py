import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def first_8b_target():
    row = json.loads((BASE / "03_datasets/8b/train.jsonl").read_text(encoding="utf-8").splitlines()[0])
    return json.loads(next(m["content"] for m in row["messages"] if m["role"] == "assistant"))


def test_orchestrator_runtime_accepts_candidate_structure():
    from app.agent.slim_orchestrator import SlimOrchestratorTurn
    SlimOrchestratorTurn.model_validate(first_8b_target())


@pytest.mark.parametrize("mutation", [
    lambda x: x.pop("decision"),
    lambda x: x.update(decision="execute_and_finish"),
    lambda x: x.update(tool_calls=[{"name": "nonexistent_tool", "arguments": []}]),
    lambda x: x.update(handoff_request={"agent": "presentation", "objective": "draw"}),
])
def test_orchestrator_rejects_malformed_output(mutation):
    from app.agent.slim_orchestrator import SlimOrchestratorTurn
    target = first_8b_target()
    mutation(target)
    with pytest.raises(Exception):
        SlimOrchestratorTurn.model_validate(target)


def test_4b_decimal_recalculation():
    from verify_4b_arithmetic import verify
    result = verify()
    assert result["passed"]
    assert result["counts"]["treatment_lift"] == 150
    assert result["counts"]["segment_lift"] == 150
    assert result["counts"]["pearson_second_coefficient"] == 150


def test_presentation_prompt_grounding_is_not_backend_provenance():
    from verify_presentation_grounding import run
    result = run()["counts"]
    assert result["prompt_grounding_passed"] == 1800
    assert result["trusted_backend_provenance_unverified"] == 1800
