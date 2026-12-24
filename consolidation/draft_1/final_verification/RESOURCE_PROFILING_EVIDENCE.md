# Resource profiling evidence

## 2026-12-19 container snapshot

Docker reported the following current container memory and CPU usage:

| Service | Memory | CPU |
|---|---:|---:|
| Backend | 379.6 MiB | 0.17% |
| Worker | 35.61 MiB | 0.00% |
| PostgreSQL | 72.86 MiB | 6.06% |
| Redis | 11.65 MiB | 0.47% |
| MinIO | 105.3 MiB | 0.00% |

The five containers shared a reported 7.61 GiB Docker limit. This is an idle or light-load snapshot, not a complete 16 GB or 32 GB capacity result.

## Frontend restoration run

Authenticated analysis did not run, so peak and post-analysis memory, resident model memory and browser workload measurements remain **BLOCKED**. The restored Vite process can serve the browser sign-in. [Integrated workflow evidence](INTEGRATED_WORKFLOW_EVIDENCE.md)

After health and unauthenticated API requests, Windows `Get-Process -Id 10876` reported a Vite Node working set of 112,308,224 bytes (107.1 MiB), peak working set of 132,489,216 bytes (126.4 MiB), and 1.5 seconds of cumulative CPU. This sample covers the development server serving local requests.

## Previous idle inventory

**PARTIALLY VERIFIED.** Idle-container snapshot on 2026-12-19 from `docker stats --no-stream`, before the disposable tests. The five containers shared a reported 7.61 GiB limit. The backend health endpoint reported the `8gb_constrained` profile and single-request concurrency. A read-only query observed two connections to the original database, including the probe.

| Container | Memory | CPU |
|---|---:|---:|
| Backend | 259 MiB | 0.21% |
| Worker | 35.49 MiB | 0.01% |
| PostgreSQL | 46.54 MiB | 0.03% |
| Redis | 11.54 MiB | 0.66% |
| MinIO | 87.64 MiB | 0.02% |

Vite was absent at the recorded port. Ollama was initially unavailable. Later its first available residency sample showed zero resident models. This inventory does not establish an application-wide peak, cancellation resource release or capacity at 8 GB. There are no measured 16 GB or 32 GB profiles. Loading and unloading, repeated and concurrent workloads, ETL, EDA, browser, cache growth, worker activity under load, shutdown and leak checks remain open. No resource policy changes were made.
