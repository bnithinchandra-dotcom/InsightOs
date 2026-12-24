import pytest
from app.agent import specialist_agents as agents


@pytest.mark.parametrize("selected,valid", [([0], True), ([], False), ([9], False), ([0, 0], False)])
def test_requested_unavailable_finding_has_constrained_selection(monkeypatch, selected, valid):
    def invoke(router, **kwargs):
        schema = kwargs["output_schema"]["properties"]["finding_ids"]
        assert schema["items"]["enum"] == [0]
        assert schema["minItems"] == schema["maxItems"] == 1
        assert schema["uniqueItems"] is True
        assert kwargs["context"]["findings"][0]["value"] is None
        assert "Select every supplied ID" in kwargs["instruction"]
        return agents.AnalyticsInterpretationAssessment(contract_version=1, finding_ids=selected), "test"
    monkeypatch.setattr(agents, "_invoke", invoke)
    evidence = agents.AnalyticsInterpretationInput(execution_id="persisted-test", dataset_id=1, file_id=2,
        source_fingerprint="a" * 64, result={"columns": []})
    kwargs = dict(objective="Report Pearson correlation", workflow_id="a" * 32,
        conversation_id=None, evidence=evidence, references=[])
    if valid:
        output, _ = agents.run_analytics_interpretation(object(), **kwargs)
        assert output.findings[0]["value"] is None
    else:
        with pytest.raises(agents.SpecialistAgentError, match="invalid finding IDs"):
            agents.run_analytics_interpretation(object(), **kwargs)
