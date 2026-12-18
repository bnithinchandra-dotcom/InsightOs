# Stage 2 Final Blockers

## Blocking items

1. **Mandatory UI acceptance is not passed.** No browser UI was operated, no
   disposable account was registered, no dataset was uploaded, and no
   screenshots exist. A frontend HTTP 200 and API health checks are not a
   substitute.
2. **No suitable project-provided raw sample dataset was found.** The target
   contains audit/reconciliation CSVs and pre-aggregated synthetic sales JSON,
   but no appropriate raw sample for the documented upload workflow. Neither
   the audit CSV nor an invented dataset was substituted.
3. **Local upload storage is unresolved.** `local_runner.py` initializes
   filesystem storage in desktop mode, but upload routes in `app/main.py` use
   its MinIO client factory. The desktop storage health check therefore does
   not prove uploads work. MinIO was not started because external services and
   Docker were prohibited.
4. **No existing model provider was configured for the acceptance run.** The
   audit process used `INSIGHTOS_LLM_PROVIDER=none`; no credentials were read
   from `.env`, added, or used. Dashboard questions and model-backed
   generation could not be validated.
5. **Source reconciliation is not closed.** The full matrix has 156
   same-path content conflicts and 741 `needs review` dispositions. These
   include application code, documentation, configuration, model/data, and
   historical artifacts; backup presence is not active integration.
6. **Git metadata is shared.** Target and acceptance use the same Git
   administrative directory, branch, and HEAD. This is an operational and
   auditability risk; no Git mutation was attempted.
7. **Migration heads diverge.** Primary has head `e8f4a91c6b20`; target and
   acceptance have head `d6f458ac12e1`. Both upgrade a fresh SQLite database,
   but no populated-primary-to-target migration or data conversion was tested.
8. **Model artifacts are preserved but not integrated.** The two primary
   weight files are absent from the target, and the target runtime registry
   references Ollama IDs rather than those local artifacts. A final trained
   checkpoint/reproducible model setup is not established by the available
   provenance evidence.
9. **Documentation decisions remain open.** All 22 primary-only Markdown
   records are hash-verified in backup but absent from active target docs. The
   two proposed unique end-to-end reports remain unintegrated. The 135-row
   path investigation contains one unverified related-implementation
   candidate.

## Additional risks

- The dashboard quota enforcement is five successful generations per
  three-hour window, but backend denial copy says “this week” and the frontend
  expects missing `window_days`.
- Four backend tests were skipped. Three require PostgreSQL/MinIO; one requires
  a missing local CSV. PostgreSQL/MinIO behavior is therefore not verified.
- Frontend lint completed with four warnings.
- The previous application/browser smoke report is historical; the current
  service smoke did not exercise the UI.
- Port 8000 already had a listener (PID 43920); its command was not inspected,
  and it was not stopped or used. The disposable backend used port 8123.

## Required before any Phase 3 recommendation

Resolve the file conflicts and open dispositions, decide migration authority
and conversion policy, establish the target model-artifact/runtime mapping,
resolve the local upload-storage path, provide an approved sample/provider
configuration, and complete the full browser-based workflow with screenshots
and safe cleanup. Do not treat the current partial smoke or mocked/unit tests
as acceptance.

**Decision: FAIL - Phase 2 work is still required.**
