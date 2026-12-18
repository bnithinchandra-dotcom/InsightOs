# 8B runtime compatibility

`SlimOrchestratorTurn.model_validate` accepts all 2175 candidate turns. This is structural compatibility only. The actual runtime uses registered tools with Pydantic arguments and `handoff_request.agent=data_intelligence`; the source's three conceptual specialist labels have no one-to-one runtime handoff field. 1575 turns still need source-supported executable action resolution, and 15 queued turns need trusted backend state.
