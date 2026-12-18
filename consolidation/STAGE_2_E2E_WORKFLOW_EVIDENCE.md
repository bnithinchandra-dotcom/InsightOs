# Stage 2 E2E Workflow Evidence

## Startup and environment

The target's documented local runner was used with a fresh session-only SQLite
database and filesystem-storage directory. `INSIGHTOS_LLM_PROVIDER=none` and
`INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED=false` were set. No Docker, external
database, Redis, MinIO, or remote model provider was started or contacted.

The successful backend launch was:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
$env:DATABASE_URL='sqlite:///C:/Users/NITHIN/.copilot/session-state/3e7bb642-d82b-47a0-8a0f-f8cdeb23e914/files/stage2-e2e-runtime.sqlite3'
$env:INSIGHTOS_DATA_DIR='C:\Users\NITHIN\.copilot\session-state\3e7bb642-d82b-47a0-8a0f-f8cdeb23e914\files\stage2-e2e-runtime'
$env:INSIGHTOS_STORAGE_PATH='C:\Users\NITHIN\.copilot\session-state\3e7bb642-d82b-47a0-8a0f-f8cdeb23e914\files\stage2-e2e-runtime\objects'
$env:INSIGHTOS_API_PORT='8123'
$env:INSIGHTOS_LANGGRAPH_CHECKPOINT_REQUIRED='false'
$env:INSIGHTOS_LLM_PROVIDER='none'
$env:INSIGHTOS_RUN_INTEGRATION='0'
Push-Location 'C:\Users\NITHIN\Desktop\InsightOs2\backend'
& 'C:\Users\NITHIN\AppData\Local\Programs\Python\Python314\python.exe' -m app.local_runner
```

The frontend launch was:

```powershell
$env:VITE_API_PROXY_TARGET='http://127.0.0.1:8123'
Push-Location 'C:\Users\NITHIN\Desktop\InsightOs2\frontend'
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Port 8000 already had a listener (PID 43920); its command was not inspected,
and it was not stopped or used. The documented proxy override was used for the
disposable backend port.

## Observed responses

The API probe command was:

```powershell
$urls=@('http://127.0.0.1:8123/health','http://127.0.0.1:8123/health/database','http://127.0.0.1:8123/health/storage','http://127.0.0.1:8123/health/redis')
foreach($u in $urls){ & curl.exe -sS --max-time 8 -i $u }
```

The frontend probe command was:

```powershell
& curl.exe -sS --max-time 8 -o NUL -w 'FRONTEND_HTTP=%{http_code} CONTENT_TYPE=%{content_type} BYTES=%{size_download}`n' http://127.0.0.1:5173/
```

The probes returned HTTP 200 for:

```text
http://127.0.0.1:8123/health
{"status":"healthy","service":"InsightOS","version":"0.1.0"}

http://127.0.0.1:8123/health/database
{"status":"healthy","database":"sqlite"}

http://127.0.0.1:8123/health/storage
{"status":"healthy","storage":"minio","buckets":{"insightos-raw":"available","insightos-processed":"available","insightos-exports":"available"}}

http://127.0.0.1:8123/health/redis
{"status":"healthy","redis":"available"}
```

The frontend root at `http://127.0.0.1:5173/` returned HTTP 200 with
`text/html` (1,216 bytes). This is an HTTP response, not visual/browser
verification.

Health interpretation is limited: in desktop mode Redis health returns
available without a Redis connection, and storage health checks the local
filesystem store. `app/main.py` defines its own MinIO client factory used by
upload routes, while `storage_init.py` initializes the filesystem store in
desktop mode. Therefore these health responses do not prove that the UI upload
workflow can store files.

## Sample, provider, and UI constraints

The target-wide tabular-file inventory found audit/reconciliation CSVs and
pre-aggregated synthetic sales JSON, but no suitable raw project-provided
sample for the upload workflow. No alternative dataset was invented or
substituted.

The current process environment did not contain `INSIGHTOS_LLM_PROVIDER` or
`OPENAI_COMPATIBLE_API_KEY` before startup; the audit explicitly set the
provider to `none`. The root `.env` was not read. No new credentials were
created or used.

Browser/computer-use tools were not available to the session, so no UI clicks,
form submissions, chart editing, refresh/reopen checks, or screenshots were
performed. No registration API call was used as a substitute for UI
registration.

The preliminary frontend command
`npm run dev -- --host 127.0.0.1 --port 5173 --strictPort --cacheDir C:\Users\NITHIN\.copilot\session-state\3e7bb642-d82b-47a0-8a0f-f8cdeb23e914\files\stage2-e2e-vite-cache`
exited before startup because this Vite CLI rejected `--cacheDir`. The
preliminary backend preflight condition
`if(Test-Path -LiteralPath $data -or (Test-Path -LiteralPath ($db -replace '/', '\')))`
also exited before startup because PowerShell parsed `-or` as a `Test-Path`
parameter. Both were corrected before the successful local service smoke.

## Cleanup and side effects

No account, dataset, dashboard, or test credentials were created. The
disposable API and frontend processes (PIDs 19484 and 17784) were stopped with
`Stop-Process -Id`; ports 8123 and 5173 were verified closed. The pre-existing
listener on port 8000 was not touched. No model artifact, source worktree, or
preservation backup was changed.
