# Phase 3 Stage C1 test plan

## Provider tests

The mock suite covers:

- Complete and fragmented NDJSON
- Multiple provider objects in one buffer
- Malformed JSON
- Provider error fields
- Missing completion marker
- Request deadline timeout
- Async cancellation
- Oversized chunks and output
- Hidden-thinking byte accounting
- Source cleanup

All provider tests use synthetic async iterators. No Ollama or network service is used.

## Backend lifecycle tests

The mock suite covers:

- Successful status/progress/validation/completed ordering
- Authentication failure event
- Foreign-conversation failure event
- Processing lease conflict
- Provider failure
- Validation failure
- Persistence failure
- Duplicate terminal event
- Supersession cancellation
- Client-disconnect distinction
- Completion only after mocked persistence

These tests do not touch a real database or conversation.

## Existing authentication and conversation tests

Run the existing backend API, account budget, model lifecycle, router, and hardening
tests. They verify real session and ownership code, but provider doubles remain mocked.

## Frontend tests

Existing `assistantStream.test.js` coverage includes:

- Fragmented and complete events
- Malformed JSON
- Repeated sequences
- Foreign conversation events
- Unsafe payloads
- Oversized events
- Text-delta suppression
- Missing or duplicate terminal events
- Abort behavior
- ReadableStream cleanup

## Required commands

```powershell
Set-Location "C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance"
$env:PYTHONPATH = "backend"
python -m pytest backend/tests/test_agent_streaming_integration.py backend/tests/test_agent_streaming_foundation.py backend/tests/test_agent_api.py backend/tests/test_account_model_budget.py backend/tests/test_hardening.py -q --tb=short

python -m pytest backend/tests -q

Set-Location frontend
npm test -- --run
npm run build
```

## Live behavior not tested

No live Ollama stream, no live FastAPI streaming route, no browser network stream,
no live specialist workflow, no live persistence interruption, and no warm/cold
residency experiment were tested.
