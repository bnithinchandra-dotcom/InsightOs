# Draft 1 evidence-driven analytics

## Architecture and changes

The durable request graph already planned from the objective, dispatched registered tools, replanned after public retrieval, paused for clarifications and approvals, and checkpointed specialist stages. Successful engine work previously went from claim validation and interpretation straight to presentation. The model had no task-level decision after observing the result. Dataset overviews still begin with admitted-file metadata and a bounded exploratory pass. Dashboard generation and cleaning retain their own existing paths.

The new review receives the original objective, authorized schema, attempted action and persisted execution identity, validated 4B findings, and bounded deterministic measurements. Qwen3 8B can mark evidence sufficient, acknowledge a limitation, or propose one distinct authorized operation. The graph retains at most two reviewed actions. It persists the observable decision, reason, evidence and validated proposal under `request:review:<round>`, and includes those task references on the final message. The scheduler still executes tools and owns idempotency. Dataset and file identity, registered parameters, operation intent and duplicate exclusion are backend checks. Uncertain execution still requires reconciliation.

The 4B interpreter can select verified regional means, medians and counts. For a dataset overview, 0.6B can choose up to three verified analyzed fields to lead the presentation. The renderer owns the final numerical values. An explicit earlier-result request retrieves a current EDA record that was shown in the same owned conversation, with source and normalized-artifact checks. This retrieval does not rerun the engine.

## Acceptance scope

The original application was not restarted and was not used for writable tests. Disposable PostgreSQL is exercised by `.venv\Scripts\python.exe backend/scripts/run_disposable_postgres_tests.py`. The synthetic local-model review uses the production review contract and deterministic EDA, outside the authenticated application and its database. All four role assignments are unchanged.

### Live model decisions on synthetic data

Objective: “Compare sales performance by region. Explain any difference supported by the data.” The six-row fixture contained Sales values 10, 12 and 14 for North, and 42, 48 and 54 for South. The first deterministic execution, `engine:synthetic-1`, was univariate on Sales. Its receipt contained the analyzed column, six observations, quartiles and a verified schema containing Region.

Qwen3 8B returned `investigate/insufficient` after 57.35 seconds. It explained that univariate evidence could not compare regions and selected registered bivariate EDA on Sales and Region. Registry validation accepted the proposal within synthetic dataset 7, file 11 and table 0. The distinct execution `engine:synthetic-2` measured North mean 12 and South mean 48 across three rows per region. With that receipt and no further actions offered, Qwen3 8B returned `finish/sufficient` after 44.01 seconds and proposed no third operation. Its rationale used the word “significantly.” The engine returned group means and counts, and final rendering makes no statistical significance claim from that rationale.

Qwen3 0.6B separately returned completed presentation status and selected the verified Sales and Region columns in 5.40 seconds. Earlier live attempts produced an inconsistent review envelope, a provider timeout and an unverified presentation selection. The revised contract uses explicit review decision instructions, one bounded repair and integer presentation candidate IDs. These live probes have synthetic identities; the persisted application receipts below used controlled model responses.

### Disposable PostgreSQL receipts

The seven scenarios use controlled model responses and real normalized Parquet analytics. The initial user objective was `summarize Dataset1 in bullet points`. Current file metadata, the first engine artifact, and bounded interpreted findings were given to the reviewer. The fixture records the selected actions and rationale, verifies the persisted response and actual task counts, and replays the same request.

| Scenario | Workflow / assistant message ID | Persisted engine task IDs | Review decision | Final status |
|---|---|---|---|---|
| finish | `8e81607e5045a5f1fd6cdea304daaa24` / 17 | `0d9847ddc6a94bdd80527d7f855fd7fd` (completed) | `request:review:1` finish (sufficient) | completed |
| investigate | `7c33dd4e366a2454afbc5d4ae7b38553` / 23 | `bd46ca9a995d4fc1a5c3e8a24a4619c0` (completed), `8f7140a3aadc4d4a9b27102a4be3519c` (completed) | `request:review:1` investigate (unexpected) → `request:review:2` finish (sufficient) | completed |
| anomaly | `85149fce281b879cab9d349e83f0535a` / 25 | `9bf68c0f95264e4789dc5e2ca462cc2a` (completed), `2f9861356ed84a2290d847bdecc31bec` (completed) | `request:review:1` investigate (unexpected) → `request:review:2` finish (sufficient) | completed |
| limited | `6c8eee568ce0d4d5068ec943b72fdf03` / 27 | `cb616c2277cf4797a747f4c0bd5ca909` (completed) | `request:review:1` limited (insufficient) | partial |
| repeat | `b49509bc75892c056943e8661635b877` / 29 | `63372d3e403444c59ffe1534d45a899a` (completed) | `request:review:1` investigate (unexpected) | partial |
| failed_followup | `3c549c63733e751a30c0e6ade6eebfba` / 31 | `1498a02af1ad4210aa05dca8e11586f6` (completed), `6c800a7f99fa46899e7de00432678699` (failed) | `request:review:1` investigate (unexpected) → `request:review:2` limited (failed) | partial |
| presentation_timeout | `9d375ca7890e82870cc1fce4c6a47662` / 33 | `770afef18d04496e86aca46297805e9f` (completed) | `request:review:1` finish (sufficient) | partial |

The regional investigation selected bivariate Sales and Region to check the group difference. Result 4 returned East mean 20 across one record and West mean 10 across two records. The anomaly investigation received one Sales outlier from the initial overview, selected a distinct robust anomaly screen, and persisted result 6 with one flag across nine observations. The duplicate proposal was recorded and rejected before dispatch. The failed regional follow-up reported a controlled `row_limit` and retained the earlier verified result. The presentation-timeout case likewise replayed the same partial response without another engine execution.

The finish case also submitted `Explain the previous result` and verified that the same EDA record was retrieved. It then submitted `Compare regional performance` as a changed objective. That created a separate workflow, inspected metadata and persisted a bivariate result. The earlier-result request added zero engine analyses.

### Regressions

| Suite | Outcome |
|---|---|
| Full backend | 1,482 passed, 25 skipped, 768 subtests passed |
| Focused graph, review and presentation | 106 passed, one opt-in test skipped |
| Disposable PostgreSQL | 26 passed, 0 skipped |
| Full frontend | 142 passed across 19 files on the two-worker rerun |

The first frontend run had three failures during concurrent workload testing. The rerun required no frontend changes. The full backend default run excludes dedicated-service and opt-in live probes. Disposable PostgreSQL independently runs those configured PostgreSQL workflow cases.
