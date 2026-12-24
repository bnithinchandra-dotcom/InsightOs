# InsightOS C2.1 independent audit corrections

## Round 2 correction status

Round 2 is implemented as source and test corrections, but it is **not** a second
independent review approval.

- Ambiguous legacy workflow evidence is quarantined by the migration when
  `workflow.source_scope.stream_test` is true, in addition to marked assistant
  messages and stream failure codes.
- `_bounded_history` excludes a marked legacy assistant reply together with its
  immediately preceding user turn.
- Confirmed no-generation HTTP/status outcomes settle with zero accounting.
- Readable provider usage is attached to malformed completion errors.
- Strict NDJSON parsing rejects `NaN`, `Infinity`, and `-Infinity`.
- Residency census entries are validated; incomplete or mixed entries fail closed.
- Disconnect cleanup owns settlement/finalization workers through repeated
  cancellation delivery.

## A. Repository safety

Acceptance checkout at the expected HEAD 2007af24a80fde574c507de2b9946b490ee941c9 on integration/langgraph-acceptance. The initial snapshot held 75 modified tracked files and 53 untracked files. Existing work outside the audited files and the independent review were checked against the initial status and file hashes. Branch and HEAD stayed fixed. The verification details and final counts appear with the test results.

## B. Architecture

The authenticated test route owns a distinct conversation mode, records a user turn and workflow at admission, and acquires the existing process inference slot without a background acquire worker. A short account transaction reserves usage at provider handoff. The provider iterator and model lease both finish cleanup before the slot is released. Usage settlement and atomic assistant persistence follow independently. The route sends only classified status and timing metadata.

## C. Corrections and acceptance evidence

| Finding | Root cause and implementation | Regression evidence and status |
| --- | --- | --- |
| F1 | Test turns formerly shared open ordinary conversations. The authoritative Conversation.is_stream_test field and dedicated creation route set mode server-side. Normal list, detail, message submission and workflow detail paths enforce the boundary. Recovery never converts a test workflow into ordinary history. [API](../backend/app/agent/api.py) | Actual route creates and runs a dedicated stream, checks ordinary list and detail, captures two buffered calls at the runtime boundary, and verifies recovery and payload rejection. Verified for new and identifiable migrated conversations. Ambiguous legacy records are described below. |
| F2 | Only successful replies formerly reached the meter. The account reserve and settle transactions update the existing budget and persist an idempotent receipt in workflow source scope. Known components survive truncation, provider errors, downstream persistence failure and disconnect. [Account budget](../backend/app/agent/account_budget.py) | Route tests use the real SQLite-backed account ledger to verify no dispatch, measured success and truncation, unknown and partial aborts, disconnect, duplicate settlement, persistence failure and cooldown. Buffered admission checks the same reservation. Verified in process. |
| F3 | Previously all cancellation paths just closed the stream. The isolated ASGI response tracks receive/send loss, delivers cancellation into a generator suspended during a progress send, and bounds each send. The generator reconciles state and emits one safe terminal according to the authoritative commit. [API](../backend/app/agent/api.py) | Actual ASGI tests cover provider and progress-send cancellation, disconnect, flush rollback and cancellation after durable commit. Concrete mocked HTTP cleanup survives repeated cancellation. Verified for writable in-process ASGI paths. |
| F4 | Route-specific lifecycle managers let one path miss another's failed release. Both now share the endpoint manager. Interrupted generation requires positive unload acknowledgement and model absence. Unknown state blocks fresh dispatch until a bounded unload and residency check succeed. [Lifecycle](../backend/app/agent/model_lifecycle.py) [Router](../backend/app/agent/model_router.py) [Provider](../backend/app/agent/providers.py) | Tests exercise both route orderings, failed and delayed release, invalid acknowledgement and recovery. Cross-path in-process behavior verified with a mocked remote endpoint. Real Ollama and coordination across processes remain unverified. |
| F5 | Recovery formerly locked only the workflow while stream finalization wrote both records. Both stream mutation paths now lock conversation then workflow. Completion requires the expected token and a running workflow. Failure and recovery cannot overwrite newer workflow state and can clear a still-owned token on an already terminal row. [API](../backend/app/agent/api.py) | Route tests exercise recovered-before-persist, completed-before-recovery, existing terminal workflow with an owned token, repeated recovery, supersession with a distinct newer workflow and rollback. Application invariants verified with SQLite. PostgreSQL lock interleavings remain unverified. |
| F6 | The async route formerly blocked on synchronous SQL while owning the semaphore and held the account's row lock through inference. Stream database work now runs in owned workers. PostgreSQL stream writes set local wait limits. Budget reservation commits before provider execution. The provider lock covers model/transport cleanup and bounded early progress sends, then releases before persistence and terminal sends. [API](../backend/app/agent/api.py) [Account budget](../backend/app/agent/account_budget.py) | Queue, provider and unload delays, initial send failure, stalled connected send, actual disconnect, reservation exclusion and lock reuse are exercised in process. PostgreSQL deadline SQL is asserted with a mock dialect. Real DB contention and proxy behavior remain unverified. |
| F7 | The JSON decoder formerly resolved repeated names by last value. A single object-pairs hook rejects duplicates at every nesting level. The reader exposes accepted records in order so a later malformed record in the same network chunk cannot erase earlier usage. [Provider](../backend/app/agent/providers.py) | Parser tests cover generic, done, error and nested duplicates with newline and EOF. Concrete mocked HTTP tests preserve prior accepted usage before a duplicate and retain existing UTF-8, framing and size checks. Verified in process. |

## D. Migration and compatibility

Revision b42f20ce18a7 adds a default-false conversation mode and two nullable user reservation fields. The upgrade quarantines entire conversations identified by historical assistant metadata, stream-specific workflow source scope, or unambiguous stream failure/cancellation codes. A user-only legacy turn with no workflow or message marker remains undecidable and is not quarantined by a weak heuristic. Quarantining mixed conversations preserves stored rows and removes them from ordinary readers. The runtime also removes a marked assistant reply and its immediately preceding user turn from provider history. The schema changes are reversible when no isolated history or reservation is present. The downgrade guard blocks removing the boundary over protected rows. Upgrade and guarded downgrade were exercised only on in-memory SQLite. No live schema was changed. [Migration](../backend/app/migrations/versions/b42f20ce18a7_isolate_stream_test_conversations.py)

## E. Budget semantics

The account rule remains 25,000 tokens followed by a three-hour cooldown. Slots that fail before provider handoff or are confirmed to have failed connection acquisition are refunded or never debited. After handoff, unknown consumption is charged through an explicitly estimated allowance. The input allowance uses UTF-8 byte length plus 64 for framing. The output allowance uses the configured maximum requested for the trial. Each reported provider count replaces its corresponding allowance. The receipt preserves measured components separately, including zero, and prevents duplicate settlement. A process loss can leave a prepaid allowance. Expiry prevents an old settlement from reversing a newer reservation or cooldown. An ambiguous write or transport failure after handoff uses the allowance because remote dispatch cannot be determined.

## F. Lifecycle and event ordering

The configured queue timeout bounds acquisition only. The model slot remains held through the provider transport cleanup and verified release or the transition to an uncertain lifecycle state. On later requests, recovery makes one control-plane unload attempt and checks residency before dispatch. It issues no inference retry. Normal buffered inference retains its existing retry policy, role selection and stream=false configuration. Both paths retain keep_alive=0.

Before persistence, cancellation wins once observed. During preparation, a worker checks cancellation and disconnect again after flush. Once synchronous commit has taken effect, the assistant message, workflow completion and token release are authoritative even if the client never receives its terminal. A second terminal is refused by the emitter. If sending a terminal itself fails, delivery is ambiguous and is not retried. Receipt settlement and failure cleanup continue after transport loss. Finalization does not hold the inference slot.

Public progress includes output_checks_passed, which means provider framing, completion, presence and size checks. Ordinary assistant claim and evidence validation remains a separate pipeline. Conversation text, provider text and thinking are excluded from the stream events.

## G. Test results

The correction-focused run passed 83 tests with 77 subtests. The full backend run passed 1198 tests with 724 subtests and four skips. `git diff --check` passed for the correction-touched files; an existing global check also found unrelated trailing whitespace in `slim_orchestrator.py`. Tests use SQLite and mocked providers and transports. [Test results](PHASE_3_STAGE_C2_1_TEST_RESULTS.md)

## H. Known limitations

Real Ollama unload acknowledgement and runner stoppage, PostgreSQL locking and commit ambiguity over a lost connection, real proxies and multiple backend processes were not exercised. A process-local shared manager cannot serialize or retain uncertainty across processes or restart. The database-backed account reservation provides per-account protection across processes while valid. Per-statement SQL and per-send timeouts are not an end-to-end deadline. Connection pool waits and driver cleanup have separate bounds. Repeated database failure can require stale-workflow recovery. Forced process termination can prevent terminal delivery or reconciliation.

## I. Stage decision

**NOT READY — CORRECTIVE IMPLEMENTATION REMAINS UNDER VERIFICATION**

The backend corrections are implemented and the focused/full backend suites pass.
PostgreSQL contention, exact repeated ASGI cancellation, cross-process crash
reconciliation and live Ollama behavior still require separate evidence.

## J. Next stage

The next stage would evaluate how validated, durable assistant output can enter a normal-chat streaming contract. Its implementation is outside this correction.
