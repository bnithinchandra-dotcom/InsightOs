# Current durable request architecture

```mermaid
flowchart TD
    HTTP[Authenticated normal chat HTTP] --> Admit[Owner/conversation checks + PostgreSQL advisory lock]
    Admit --> Ledger[Persistent request/continuation ledger]
    Ledger --> Validate[validate_request: strict JSON state + ownership]
    Validate --> Route[classify_request]
    Route --> Everyday[everyday_chat: Qwen3 1.7B / no data tools]
    Route --> Plan[orchestrator_plan: Qwen3 8B]
    Plan --> Check[validate_plan: public registry + scope + runtime policy]
    Plan --> Repair[One bounded contract repair]
    Repair --> Plan
    Check --> Clarify[await_clarification: durable interrupt]
    Clarify --> Answer[Owned answer admitted on SAME workflow]
    Answer --> Plan
    Check --> Prepare[prepare_specialist]
    subgraph ExistingSpecialist[Existing specialist LangGraph - advanced at central boundaries]
        Prepare --> Source[Source validation + 4B evidence/analytics decision + execution gate]
        Source --> Dispatch[dispatch_tool / existing registered scheduler]
        Dispatch --> Engines[Deterministic ETL / EDA / analytics engines]
        Engines --> Evidence[validate_evidence / existing claim and provenance checks]
        Evidence --> Analytics[analytics_handoff: Qwen3 4B interpretation]
        Analytics --> Presentation[presentation_handoff: Qwen3 0.6B / validated candidates]
    end
    Route --> Cleaning[prepare_cleaning / existing backend preview]
    Cleaning --> Approve[await_approval: durable interrupt]
    Approve --> Decision[Owned approve/reject + exact plan fingerprint]
    Decision --> Confirm[Existing confirmation / expiry / source checks]
    Decision --> Reject[Reject without protected execution]
    Route --> Quota[reserve_dashboard]
    Quota --> Dashboard[generate_dashboard: deterministic report]
    Dashboard --> DashPresentation[present_dashboard: existing 0.6B adapter]
    DashPresentation --> SaveDashboard[save_dashboard + quota settlement]
    Everyday --> Final[validate_final_response]
    Presentation --> Final
    Confirm --> Final
    Reject --> Final
    SaveDashboard --> Final
    Final --> Persist[Transactional assistant finalization / same response identity]
    Ledger --> Records[(PostgreSQL conversations / workflows / tasks / results)]
    Dispatch --> Records
    Persist --> Records
    Validate -. request thread .-> Saver[(Existing PostgreSQL LangGraph saver)]
    Clarify -. checkpoint .-> Saver
    Approve -. checkpoint .-> Saver
    ExistingSpecialist -. stable specialist thread reference .-> Saver
    Saver --> Recover[Rebuild services / validate restored state / reconcile execution]
    Recover --> Validate
```

The central state holds bounded JSON IDs/references. Plans and final response
artifacts live in existing workflow task records. Both graph levels use the same
supported PostgreSQL saver. Completed engine receipts are reused; uncertain
non-idempotent reservations are blocked rather than blindly replayed. The legacy
ephemeral callback adapter cannot accept a checkpointer and is not the supported
PostgreSQL HTTP controller.

See `CENTRAL_LANGGRAPH_ORCHESTRATION_REPORT.md` and
`END_TO_END_RECOVERY_EVIDENCE.md` for implemented versus runtime-verified status.

## Historical dispatcher diagram and limitations

The following diagram/text is retained as the previous milestone snapshot; its
limitations are superseded by the current controller described above.

```mermaid
flowchart TD
    UI[React conversation workspace / buffered JSON] --> API[FastAPI authentication / ownership / conversation row lock]
    API --> Admission[Stable client request ID / workflow primary key / persisted user message]
    Admission --> Validate[Request graph: validate_request]
    Validate --> Route[select_request_route]
    Route --> Everyday[everyday_chat: Qwen3 1.7B / no tools]
    Route --> Data[specialist_graph callback: existing data runtime]
    Data --> Shortcuts[Existing deterministic inspection / cleaning / dashboard paths]
    Data --> Planner[Qwen3 8B orchestrator planning loop]
    Planner --> Scheduler[Authorized registered tool scheduler / persisted task identities]
    Planner --> Specialist[Existing specialist LangGraph]
    Specialist --> Source[Validate input and current source]
    Source --> Intelligence[Qwen3 4B Instruct: data evidence handoff]
    Intelligence --> Decision[Qwen3 4B Instruct: analytics decision]
    Decision --> Gate[Execution gate / source recheck]
    Gate --> Scheduler
    Scheduler --> Engines[ETL / normalization / EDA / deterministic analytics]
    Engines --> Evidence[Claim / provenance / result validation]
    Evidence --> Interpretation[Qwen3 4B Instruct: verified interpretation]
    Interpretation --> Presentation[Qwen3 0.6B: validated presentation candidates]
    Presentation --> Result[Existing runtime final result policy]
    Shortcuts --> Result
    Everyday --> Final[Request graph: validate_final_response]
    Result --> Final
    Final --> Complete[complete_request]
    Final --> Wait[await_clarification: terminal waiting state]
    Final --> Approval[await_approval: existing cleaning plan confirmation]
    Final --> Failure[fail_request]
    Complete --> Persist[API reconciles persisted task status / assistant persistence]
    Wait --> Persist
    Approval --> Persist
    Failure --> Persist
    Persist --> PG[(PostgreSQL conversation / workflow / task records)]
    Scheduler --> PG
    Specialist --> Checkpoints[(PostgreSQL LangGraph saver / workflow thread ID)]
    Checkpoints --> Recovery[Existing ownership-checked specialist recovery]
    Recovery --> Specialist
```

The request graph is **not** yet a durable planning/tool loop. Its wait node
records a terminal state for this invocation, not a LangGraph interrupt. The next
clarification turn currently creates a linked workflow. The specialist graph
retains the existing durable interrupt/recovery implementation. PostgreSQL
checkpoint tests use a real saver but substitute specialist/engine callbacks;
they do not prove recovery of a real Ollama dataset operation.

No new model role or engine was introduced. All model assignments remain as
configured. Large datasets and execution records remain outside request state.
