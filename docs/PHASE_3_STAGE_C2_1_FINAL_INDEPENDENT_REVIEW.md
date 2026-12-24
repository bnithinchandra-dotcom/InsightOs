# InsightOS C2.1 final independent verification review

**HOLD C2.1 — CORRECTIONS REQUIRED.**

The original generation-semaphore acquisition race is fixed. The remaining blockers are visible in the current code. The streaming test route writes unchecked model replies into ordinary chat history, some requests that have consumed inference bypass token accounting, and cancellation can end an otherwise writable stream without a terminal event. The previous passing suite does not establish these guarantees.

## Scope and evidence

Reviewed `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance` on `integration/langgraph-acceptance` at `2007af24a80fde574c507de2b9946b490ee941c9`. The initial snapshot had 75 modified tracked paths and 52 untracked paths. This review used source inspection and traced interleavings. It did not execute tests, inference, migrations, or services. Test counts below are historical evidence from the existing test report. This report is the sole new file.

| File | Functions and paths inspected |
| --- | --- |
| `backend/app/agent/api.py` | `_acquire_stream_generation_lock`, `_IsolatedStreamResponse`, `stream_test_conversation` and its finalizers, `_message_response`, `get_conversation`, `send_conversation_message`, `recover_chat_workflow` |
| `backend/app/agent/providers.py` | Parser methods `feed`, `finish`, and `_parse_line`. Reader method `__aiter__`. Provider methods `stream_complete`, `complete`, `loaded_models`, and `unload_model`. |
| `backend/app/agent/model_lifecycle.py`, `model_router.py`, `account_budget.py` | Async lease entry and exit, threaded transition wait, resident-model release, shared semaphore and buffered completion, account generation and token recording |
| `backend/app/agent/contracts.py`, `runtime.py` | `AssistantStreamEvent`, `AssistantStreamEventEmitter.emit`, `_bounded_history`, and the normal assistant claim-validation path |
| `backend/app/workflow_execution.py`, `database.py`, `auth.py`, `authorization.py`, `main.py` | Workflow recovery and final state calculation, session setup, current-user and scope checks, router and ASGI middleware boundaries |
| `backend/tests/test_agent_streaming_integration.py`, `test_agent_streaming_foundation.py` | Concrete mocked HTTP provider, parser and emitter, actual ASGI route, semaphore and lifecycle fixtures, auth and transaction assertions |
| `frontend/src/ConversationWorkspace.jsx` | Ordinary conversation retrieval and rendering of returned messages |

## Generation lock and resource ownership

1. **Waiting.** The route polls the same process-local `BoundedSemaphore(1)` used by buffered inference. Failed attempts never take ownership. Cancellation can interrupt the sleep, and no acquisition worker remains to obtain the semaphore later. The monotonic queue deadline is checked after each sleep. See `api.py:1995` and `model_router.py:108,264,376`.
2. **Acquisition handoff.** The successful try, return from the acquisition coroutine, and assignment to `lock_acquired` do not suspend. Cooperative task cancellation can be pending here, but it cannot be delivered between these operations. The next ASGI send or await can be cancelled with ownership already recorded. A timed-out or cancelled waiter never releases another request's slot. See `api.py:1999–2008,2234–2251,2455–2457`.
3. **Execution and local cleanup.** The response listens for disconnects while waiting for provider data. Its sender closes a generator suspended at a yield, and its parent finalizer covers termination before iteration starts. The provider iterator closes before the account and model lease contexts unwind. Async model lease entry and exit keep explicit references to their workers and wait for them under cancellation. Entry that succeeds after cancellation is matched by an exit. These paths close the original local semaphore leak. See `api.py:2017–2044,2268–2307`, `providers.py:894–942`, and `model_lifecycle.py:19–29,179–227`.
4. **Guarantee boundary.** The route releases exactly once if the owner reaches its finalizer. It holds the slot through later progress sends, synchronous database work, and terminal delivery. These operations are outside the provider deadline, and a client that stays connected can still experience backpressure. Transport closure or a finished local release attempt does not prove that the remote runner stopped. See findings F4 and F6.

## NDJSON parser

| Requirement | Assessment |
| --- | --- |
| Fragmented UTF-8 and multiple records per chunk | Satisfied. `feed` buffers bytes and splits on newlines, then decodes complete records. Concrete provider and parser tests cover both forms. See `providers.py:81–122,151–160` and integration tests at lines 65 and 253. |
| Valid final record without newline | Satisfied. `finish` returns the parsed EOF record and the reader yields it. See `providers.py:124–142,279–280`, the foundation test at line 51, and the integration test at line 253. |
| Invalid EOF, missing marker, duplicate marker, and data after completion | Malformed EOF and missing completion fail. A second completion record or any later nonempty record fails through the same gate. Duplicate member names inside one JSON object remain accepted by the decoder. See `providers.py:124–160,205–219` and integration test line 233. |
| Malformed UTF-8 and invalid Unicode text | Satisfied for the decoded record and the content/thinking fields. Tests include invalid byte sequences and escaped unpaired surrogates. See `providers.py:154–160,198–203` and integration test line 233. |
| Record, network-chunk, wire-input, and output limits | Satisfied at the application parser boundary. Raw chunks, individual lines, aggregate wire bytes, and combined content/thinking bytes have separate caps. The route bounds the final persisted text. Allocation by the HTTP transport occurs before these checks. See `providers.py:50–71,96–122,144–149,198–203`, `api.py:2323–2327`, and integration test line 263. |
| Timeout, cancellation, and cleanup | Partial-record timeout, single cancellation, and early close reach parser and HTTP cleanup in mocked tests. The monotonic deadline covers request establishment and reads. Cleanup and remote termination have separate limits. See `providers.py:255–292,846–859,894–942` and integration tests at lines 280 and 314. |

## Database and event lifecycle

**Admission transaction.** The authenticated owner and project/dataset scope are checked. Under the conversation row lock, the route rejects an active lease, adds the user message and a new workflow, stores the request token, and commits. The user message is intentionally durable even when later generation fails. See `api.py:2047–2141`, `auth.py:87–130`, and `authorization.py:10–24`.

**Success transaction.** After provider output checks, a new session locks the conversation row and compares the request token. The success transaction stages the assistant message, workflow completion and response, and token clearing together. An explicit flush is followed by a pending-cancellation check before synchronous commit. A cancellation already observed at that point unwinds the session and rolls back all three writes. A disconnect not yet observed when a synchronous commit starts cannot undo it. A committed answer can survive without delivery of its terminal event. See `api.py:2335–2419` and the actual-route test at `test_agent_streaming_integration.py:825`.

**Failure and supersession:** Finalization uses the original workflow UUID, verifies its owner and conversation, and individually compares the original token before changing the conversation. Consequently an older request cannot modify a newer request's workflow or clear its token through these paths. The original workflow can still race its own recovery endpoint, as described in F5. Transient cleanup failure has one further attempt at response close. Two database failures can leave the old workflow running until another operational action resolves it. See `api.py:2146–2187,2338–2357,2407–2419`.

**Event publication:** The success event is constructed after commit. The emitter refuses a second terminal event, `text_delta`, unknown/private keys, and nested payloads in public fields. The route publishes fixed prose and classified provider error codes with status/timing and record identifiers. Current provider errors use internal codes, and provider messages/content/thinking are never copied into this NDJSON endpoint's event values. The string-valued fields are not a general secret scrubber. Exactly-one delivery is verified for ordinary connected success and handled failure, but not for connected cancellation. See `api.py:2421–2454`, `contracts.py:88–110,181–236`, and F3.

## Findings

### F1 — High — The stream test can populate ordinary assistant history with unchecked model replies

`stream_test_conversation` accepts any owned conversation that passes existing scope checks, then stores the reply as a completed assistant message with a `stream_test` marker (`api.py:2064–2090,2373–2406`). Ordinary history returns those messages unchanged (`get_conversation`, `api.py:2754–2769`), and the ordinary chat path loads them into model history (`send_conversation_message`, `api.py:2854–2879`; `runtime.py:692–739,1552–1571`). There is no consumer of the marker that isolates those rows. A provider reply whose content passed only the stream checks can therefore appear as an ordinary assistant turn and influence future buffered inference, even though NDJSON itself withheld the reply. The user message from the test also enters ordinary history and can change first-turn behavior. Require server-side test-conversation isolation or an equivalent storage and reader boundary, and test both ordinary history retrieval and ordinary model input after a test stream. This is a same-account correctness boundary, not evidence of cross-account disclosure.

### F2 — High — Started inference can leave the account budget unchanged

The account lock and cooldown check are entered, but the only call to the meter is after successful stream consumption and the nonempty check. Truncation raises before final usage is saved, even when the terminal chunk includes counts. Mid-stream failure or cancellation also skips the meter. The account context still commits, but it records only usage passed to its callback. This permits consumption of local inference capacity without the intended cooldown accounting. See `api.py:2268–2307` and `account_budget.py:23–54`. The route tests replace the real account context with a no-op callback (`test_agent_streaming_integration.py:613–624)), so they cannot detect this. Agree on an accounting policy for dispatched partial/aborted requests and verify the account ledger for success, truncation, provider error, and disconnect without charging a slot that never dispatched inference.

### F3 — High — Connected cancellation can end with zero terminal events

`generate` catches provider errors and ordinary exceptions, but cancellation unwinds directly into the response finalizer. That finalizer records cancellation in the database and emits nothing. Disconnected clients cannot receive a terminal event, but this path also handles cancellation that originates in provider/generation work while the response channel is still available. The existing `TestClient` case raises `asyncio.CancelledError` from the provider without a client disconnect and explicitly expects zero terminal events. See `api.py:2017–2044,2185–2187,2433–2457` and `test_agent_streaming_integration.py:846–866`. Distinguish transport loss from generation cancellation, and require one safe terminal event in the connected test. The same test gap exists for an internally cancelled pre-commit transaction with an available response channel.

### F4 — Medium — Failed remote release can be followed by another local generation

On the failure/cancellation branch of `generation_lease`, a failed unload or residency check is logged and the primary exception re-raised. The route's finalizer then releases the process semaphore. Moreover, the isolated route and buffered router use different model-lifecycle manager keys, so the next buffered request does not inherit the isolated manager's failed release state. An Ollama request timeout/disconnect or an unload failure can therefore leave the remote state unknown while the local slot becomes available. This is a failure-containment gap, not a demonstrated overlapping real inference. See `model_lifecycle.py:151–176,229–263`, `api.py:2253–2256,2455–2457`, and `model_router.py:145–156,468–475`. Test a failed unload followed by a second buffered or isolated request and specify the condition for resuming dispatch when the provider cannot acknowledge release.

### F5 — Medium — The same workflow's recovery can race finalization, and a terminal row can strand its own token

The stream takes a row lock on the conversation, then reads and checks the current workflow with `session.get`, without locking that workflow row or using a conditional status update. The stale-workflow recovery endpoint locks the workflow row, does not acquire the conversation lock, and can mutate that same workflow. If recovery becomes eligible while the stream is running or stale, it can change the status after the stream's read and before its flush. Conversely, a status already changed by recovery makes streaming success fail, then `finish_unpersisted` returns before clearing the request's still-matching conversation token. Persistent terminal-write failure can also leave a processing lease stale. This does not let the older request touch a *different* workflow UUID or clear another token. See `api.py:2151–2187,2359–2366,2391–2406,4503–4548,4664–4678` and `workflow_execution.py:627–638,787–815`. Add a stream/recovery boundary or make workflow finalization conditional and synchronized, and test the still-owned-token case.

### F6 — Medium — The queue timeout does not bound lock ownership or synchronous database waits

The owner holds the semaphore across early/mid-stream sends, synchronous account DB work, persistence, and terminal sends. The account context holds a user row lock across provider awaits. The async route also performs synchronous conversation row-lock queries and commits without an application-level lock or statement deadline at these call sites. A blocked ASGI send with a connected peer, a row-lock wait, or unresolved provider/DB cleanup can keep the owner in the slot longer than the queue/provider timeout. DB blocking can also delay the event loop's disconnect handling. See `api.py:2048–2128,2234–2296,2309–2457`, `account_budget.py:23–54`, and `database.py:19–30`. This is a hold-time/liveness limitation distinct from the original lost-owner race. The tests cover suspended sends followed by disconnect, not an indefinitely backpressured connected send or real PostgreSQL contention.

### F7 — Low — Duplicate JSON members are not rejected

The parser rejects two separate completion records, but default `json.loads` accepts repeated keys within one record, including conflicting completion or error members. Last-value interpretation can hide a malformed provider record. Size limits and UTF-8 checks remain effective. See `providers.py:151–171,205–219`; the current duplicate-marker test at `test_agent_streaming_integration.py:233–251` uses two records. Add duplicate-member validation if strict record integrity is required.

## Test quality and residual coverage

- Provider integration tests call the concrete `OllamaProvider.stream_complete` against mocked HTTP, including status mapping, body close, timeout, early close, and a close exception. They exercise real parsing and transport lifetime in process. The buffered compatibility test calls the real synchronous provider and checks `stream=false` and `keep_alive=0`. These are meaningful tests, separate from the emitter-only suite.
- Route tests exercise real ASGI and persisted SQLAlchemy fixtures. The success test reads committed DB state when the terminal event is sent. The pre-commit test injects task cancellation after the SQL flush and checks that the assistant row is absent. Persistence and workflow write failure tests verify rollback and transient cleanup retry. SQLite does not prove PostgreSQL row-lock ordering.
- The supersession tests replace the token directly and query the latest workflow in the fixture rather than creating two distinct workflow rows and asserting both by UUID (`test_agent_streaming_integration.py:637–653,907–933,1010–1035`). They establish preservation of the token in that fixture. They do not independently verify protection of a newer workflow row or the same-workflow recovery interleaving.
- The route queue test signals from the `waiting_for_inference` event, which precedes the first semaphore attempt (`test_agent_streaming_integration.py:949–974`). Its assertion can also pass if disconnect wins before that attempt. The helper test at lines 1269–1291 removes this ambiguity by observing a failed real semaphore try. The threaded lease entry case uses a scheduler tick and short watchdogs rather than an explicit cancellation-observed handshake at lines 1039–1083. These are timing-sensitive fixtures, not proof of a live race.
- The repeated-cancellation test holds the real lifecycle release worker and checks the semaphore before allowing it to finish (`test_agent_streaming_integration.py:1197–1238`). It does not exercise repeated direct task cancellation during concrete HTTP response/client close. That cleanup uses AnyIO shielding (`providers.py:932–942`), which protects against the response's AnyIO cancel scope, but does not by itself absorb repeated direct `Task.cancel()` calls. Other untested edges include an initial ASGI send failure, acknowledged versus failed unload, and a disconnect straddling real PostgreSQL COMMIT.
- The previous report records 52 focused tests, 215 related tests and 1,177 full backend tests passing, with 4 live integration tests skipped. This audit did not rerun those commands. [Existing test results](PHASE_3_STAGE_C2_1_TEST_RESULTS.md)

## Acceptance criteria

| Criterion | Assessment |
| --- | --- |
| Cancellation-safe generation lock acquisition | Satisfied. Non-blocking semaphore acquisition has no late-acquiring worker. |
| Owner-only release and serialization | Satisfied for local cooperative cancellation in one process. Remote release/cross-process inference and bounded hold time are not established. F4 and F6. |
| Genuine async streaming and bounded NDJSON | Satisfied for the current payload, framing, limits, and specified malformed input cases, with F7's strictness gap. |
| Provider resources close on relevant paths | Verified by source and mocks for ordinary terminal paths. Repeated raw-task cancellation and actual remote cleanup are unverified. F4. |
| Accurate route lifecycle and state | Not fully satisfied. Connected cancellation and workflow recovery gaps remain. F3 and F5. |
| Failure/cancellation never emits success | Satisfied for observed cancellation before commit and handled generation failure. Commit already entered can succeed and is preserved, as documented. |
| Processing tokens cleared safely | Token ownership is checked. Cleanup can miss a still-owned token when its workflow is already terminal or repeated DB writes fail. F5. |
| Assistant persistence and workflow completion remain consistent | Atomic for a normal assistant commit. Same-workflow recovery remains a concurrent writer. F5. |
| Exactly one terminal event on a writable connection | Not satisfied. F3. |
| Security, ownership, and isolation | Session/CSRF and access checks are retained, and NDJSON stays metadata-only. Ordinary chat isolation and account metering are not satisfied. F1 and F2. |
| Buffered assistant compatibility | Buffered transport configuration is covered. Ordinary history and future input can still be changed by the isolated route. F1. |
| Critical lifecycle and regression evidence | Prior suites passed the cases they cover. Those suites lack the blocker coverage described above. |
| Documentation matches implementation | It correctly scopes output checks and synchronous commit limitations. Calling the endpoint isolated overstates the history boundary, and current event tests accept missing connected terminal delivery. |
| Repository protection | Review is limited to source reads and this new report. Existing implementation and test files are preserved. |

## Live-environment limitations

Real client/proxy backpressure, Ollama stopping after cancellation, Ollama unload failure and daemon residency, multiple backend processes, and PostgreSQL lock/commit/recovery interleavings were not exercised. The route's wire behavior was assessed from source and prior mocked evidence. No live measurements or rollout readiness are implied.
