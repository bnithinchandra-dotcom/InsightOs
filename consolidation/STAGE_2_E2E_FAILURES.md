# Stage 2 E2E Failures and Blocked Steps

## Outcome

No end-to-end workflow step was passed. The application was started and health
endpoints responded, but the required browser-driven acceptance could not
proceed. The final acceptance result is BLOCKED, not PASS.

## Step results

| Step | Result | Reason |
|---|---|---|
| Registration | BLOCKED | Browser UI was unavailable; no account was created |
| Sign-in | BLOCKED | No account/UI session |
| Sample dataset selection/upload | BLOCKED | No suitable raw sample found; upload-storage path depends on MinIO rather than the local filesystem initialization |
| Dashboard generation | BLOCKED | No uploaded dataset and no existing model provider configured |
| Dashboard saving | BLOCKED | No dashboard generated |
| First dashboard question | BLOCKED | No dashboard/dataset context |
| Second dashboard question | BLOCKED | No dashboard/dataset context |
| First graph modification | BLOCKED | No generated dashboard in the UI |
| Second graph modification | BLOCKED | No generated dashboard in the UI |
| Persistence after refresh | BLOCKED | No UI account or saved dashboard |
| Quota correctness in UI | BLOCKED | Backend quota tests passed, but no real UI-account generation was performed |

## Causes and evidence

1. **No browser interaction or screenshot evidence.** The available session
   tools did not provide browser/computer-use automation. The Vite root was
   checked with `curl.exe`; this does not count as UI acceptance.
2. **No suitable sample input.** Existing CSVs found were audit/reconciliation
   outputs, not the project's upload sample workflow. The synthetic sales JSON
   is pre-aggregated dashboard presentation data, not a raw upload dataset.
3. **Local storage inconsistency.** Desktop setup creates filesystem buckets,
   but upload routes use the MinIO factory in `app/main.py`. No MinIO service
   was started.
4. **No provider.** The audit used provider `none`; it did not read `.env`,
   create credentials, or call a remote provider.
5. **No account/data was created.** Therefore there are no passwords, account
   IDs, uploaded data, dashboards, or cleanup operations to report.

Two preliminary launch invocations did not start services: a malformed
PowerShell `Test-Path` condition was corrected, and the installed Vite rejected
an unsupported `--cacheDir` CLI option. The corrected commands and successful
service responses are recorded in
[workflow evidence](./STAGE_2_E2E_WORKFLOW_EVIDENCE.md). Neither preliminary
error was an application-code failure.

The screenshot directory is intentionally empty. No screenshot is represented
as evidence.
