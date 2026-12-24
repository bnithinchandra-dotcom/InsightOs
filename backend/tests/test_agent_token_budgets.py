import unittest
from unittest.mock import Mock

from app.agent.contracts import ModelResponse, ProviderMessage
from app.agent.model_router import RoutedCompletion
from app.agent.specialist_agents import (
    DataIntelligenceResult,
    SpecialistAgentError,
    _invoke,
)


class SpecialistCompletenessTests(unittest.TestCase):
    def _invoke_with_output(self, content: str, finish_reason: str) -> Mock:
        router = Mock()
        router.complete.return_value = RoutedCompletion(
            role="data_intelligence",
            model="fixture-model",
            response=ModelResponse(
                message=ProviderMessage(role="assistant", content=content),
                finish_reason=finish_reason,
            ),
        )
        return router

    def _invoke(self, router: Mock):
        return _invoke(
            router,
            role="data_intelligence",
            instruction="Review verified inspection evidence.",
            context={
                "workflow_id": "a" * 32,
                "objective": "Inspect this dataset",
                "operation": "run_quality_analysis",
            },
            model=DataIntelligenceResult,
        )

    def test_truncated_specialist_json_is_incomplete_not_successful(self):
        router = self._invoke_with_output(
            '{"contract_version":1,"status":"completed"',
            "length",
        )
        with self.assertRaises(SpecialistAgentError) as raised:
            self._invoke(router)
        self.assertEqual(raised.exception.code, "agent_response_incomplete")

    def test_missing_required_specialist_fields_are_rejected(self):
        router = self._invoke_with_output(
            '{"contract_version":1}',
            "stop",
        )
        with self.assertRaises(SpecialistAgentError) as raised:
            self._invoke(router)
        self.assertEqual(raised.exception.code, "agent_response_invalid")

    def test_invalid_specialist_json_is_rejected(self):
        router = self._invoke_with_output("{", "stop")
        with self.assertRaises(SpecialistAgentError) as raised:
            self._invoke(router)
        self.assertEqual(raised.exception.code, "agent_response_invalid")

    def test_specialist_invalid_output_gets_one_structured_repair(self):
        router = Mock()
        router.complete.side_effect = [
            RoutedCompletion(
                role="data_intelligence",
                model="fixture-model",
                response=ModelResponse(
                    message=ProviderMessage(role="assistant", content="{"),
                    finish_reason="stop",
                ),
            ),
            RoutedCompletion(
                role="data_intelligence",
                model="fixture-model",
                response=ModelResponse(
                    message=ProviderMessage(
                        role="assistant",
                        content=(
                            '{"contract_version":1,"status":"completed",'
                            '"summary":"Inspected.","observed_fields":[],'
                            '"recommended_operation":"run_quality_analysis",'
                            '"evidence_references":[]}'
                        ),
                    ),
                    finish_reason="stop",
                ),
            ),
        ]
        result, _ = self._invoke(router)
        self.assertEqual(result.status, "completed")
        self.assertEqual(router.complete.call_count, 2)
        repair_request = router.complete.call_args_list[1].args[1]
        self.assertIn("previous specialist output", repair_request.messages[-1].content)

    def test_optimized_specialist_uses_compact_role_prompt_and_output_budget(self):
        router = self._invoke_with_output(
            '{"contract_version":1,"status":"completed","summary":"Inspected.",'
            '"observed_fields":[],"recommended_operation":"run_quality_analysis",'
            '"evidence_references":[]}',
            "stop",
        )
        self._invoke(router)
        request = router.complete.call_args[0][1]
        self.assertEqual(request.max_output_tokens, 4096)
        self.assertIn("Inspect only supplied verified metadata.", request.messages[0].content)


if __name__ == "__main__":
    unittest.main()
