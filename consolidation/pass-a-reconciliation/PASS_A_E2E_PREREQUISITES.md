# Pass A — Browser Acceptance Prerequisites

## Status

**Not ready to execute acceptance safely.** This report identifies prerequisites
only. No app UI, account, dataset, model, quota, or external service was used in
Pass A.

## Browser and automation

The Computer Use automation tool is available in this session. Its read-only
window inventory found a running Chrome window, but no browser page or browser
version was inspected, and the existing window was not bound or touched. This
proves that a supported UI-control capability and a browser process are
available; it does not prove a clean browser profile, an app tab, or successful
UI automation against InsightOS.

For acceptance, open a fresh/controlled browser session to the consolidated
target only after confirming the local app endpoints are the expected ones.
Capture actual application screenshots with the approved UI tool; do not use
HTTP responses or tests as a UI substitute. Never reuse an existing signed-in
profile or inspect unrelated tabs.

## Required gates and present evidence

| Prerequisite | Current evidence | Pass A disposition |
|---|---|---|
| Project-provided raw sample dataset | Previous target inventory found audit/reconciliation CSVs and pre-aggregated synthetic sales JSON, but no suitable raw sample for the upload workflow. | **Missing.** Identify an approved existing raw sample in the target; do not invent or substitute an audit CSV. |
| Disposable database | Prior Stage 2 smoke used a fresh session-only SQLite database and stopped its services. | **Available as an approach, not a current running service.** Create a new disposable SQLite file under a session-only path for the later run. Never connect to a populated database. |
| Local upload storage | Filesystem object-store factory and bucket initialization exist, but prior source review found upload routes use a separate MinIO client path. | **Blocked by a likely functional defect.** Prove route-level local round-trip before attempting UI upload; see `PASS_A_LOCAL_STORAGE_ANALYSIS.md`. |
| Approved model provider | Prior smoke explicitly set provider to `none`; no credentials were read. | **Missing.** Obtain explicit approval/configuration for a supported local or remote provider. Do not read `.env` or use unapproved credentials. |
| Registration/sign-in | Target auth routes and frontend session gate exist. Registration enforces a 12-character minimum password, CSRF header, and configured session secret of at least 32 bytes; login uses secure session cookies by default. No UI registration or login has been performed. | **Unverified in UI.** Configure an isolated test session secret without reading `.env`; confirm registration, session cookie, profile, protected-route behavior, and sign-out/sign-in cycle using only a disposable account. |
| Dashboard generation and save | No generation occurred; model provider is absent and upload path is unresolved. | **Blocked.** After gates pass, create one dashboard from the actual sample and confirm owner association and saved definition. |
| Two dashboard questions | No dashboard or selected dataset exists in an acceptance run. | **Blocked.** Choose questions grounded in actual sample columns and independently calculate exact answers from the same raw data. |
| Two graph modifications | No generated dashboard was available for editing. | **Unverified.** Use supported UI controls; change two different graph properties; save, refresh, reopen, and compare persisted definitions/data. |
| Quota behavior | Backend policy is verified in code/tests, but no UI-account quota flow was performed. | **Not E2E-verified.** In the disposable DB, prove failed generation does not count and one successful saved dashboard increments exactly once; verify account token and dashboard quota independence without consuming unnecessary batches. |
| Screenshots | No screenshots were captured in prior Stage 2 audit. | **Required.** Capture registration/sign-in, uploaded sample, generated dashboard, both question responses, graph before/after, and refreshed/reopened state. Avoid screenshots containing passwords, tokens, unrelated user data, or sensitive browser state. |
| Cleanup | No account or test data was created in prior audit. Target has dashboard/dataset deletion paths but no account-delete route was found. | **Plan before running.** Prefer a new disposable DB and storage root. Delete only test account/object data through supported app methods; if account deletion is unsupported, retain a precise manual-cleanup record and remove only the isolated disposable database/storage created for the run, after evidence is captured and authorized. |

## Safe execution sequence after blockers resolve

1. Confirm target worktree is the only project used and Git metadata isolation
   risk has been addressed or explicitly accepted for non-mutating UI work.
2. Verify migrations on a new disposable SQLite database, then start the
   documented target frontend/backend without Docker or external services.
3. Use a reserved `example.com`-style email and randomly generated temporary
   password. Never write the password to reports, screenshots, logs, or Git.
4. Register and sign in through the actual UI; verify cookies/session and
   protected functionality. Keep all records in the disposable database.
5. Upload the identified project sample through the UI after the local storage
   route demonstrably uses filesystem storage. Record filename and SHA-256.
6. Generate and save one dashboard using an approved provider; verify every
   chart/KPI against source data and the saved dashboard's selected dataset.
7. Ask two data-grounded questions and independently compute/verify the answer
   from the sample.
8. Modify two chart properties through the UI, save, refresh, reopen, and
   verify persistence.
9. Verify quota state and account/dashboard separation using the disposable
   database and backend evidence; distinguish UI results from API/test results.
10. Capture screenshots and exact app/browser versions and commands, stop only
    test processes by exact PID, and clean up only the test-created account and
    data.

## Evidence boundary

- **Verified in this Pass A:** Computer Use tool is callable and Chrome is
  present in the window inventory; no UI interaction was performed.
- **Reported by prior Stage 2 evidence:** no suitable raw sample was found;
  app service smoke used isolated SQLite but was not a browser acceptance.
- **Unverified:** current browser version/profile, current sample availability,
  actual local upload, registration/sign-in, provider readiness, dashboard
  generation, Q&A accuracy, chart editing, persistence, quota through UI, and
  test cleanup path. Account deletion through the application is also
  unsupported by the inspected route set.

No services were started and no account, file, model, or database was changed
in this investigation.
