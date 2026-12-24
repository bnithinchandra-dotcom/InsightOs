# Backend audit

Audit date: 2026-12-16. Current checkout; audit only.


| Capability | Source/API/contracts and persistence | Result |
|---|---|---|
| Authentication | auth.py; `/api/v1/auth/register`, `/login`, `/me`, `/logout`; Argon2, signed nonce, DB session digest/expiry/revocation | PARTIALLY VERIFIED: isolated real ASGI lifecycle passed |
| Authorization | authorization.py authenticated owner checks; project/dataset references concealed from outsiders | Source + workspace tests; full browser multi-user audit incomplete |
| Projects/datasets | main.py project/dataset CRUD; SQLAlchemy owner metadata | Metadata creation passed in fixture |
| Upload/preview | dataset `/files`, file `/preview`; parsing.py/profiling.py, size/resource limits, object metadata, idempotency/locks | BROKEN on SQLite upload HTTP503; preview journey blocked |
| ETL | normalization.py; file `/normalize`; preprocessing.py and cleaning-plans confirmation/preprocess APIs | Canonical artifacts, typed conversions, hashes/results implemented; persisted API journey blocked |
| Quality | quality_rules.py, quality_analysis.py, quality_catalog.py; file `/quality-analysis` | Missing/duplicate/type consistency, versioned findings/score/evidence contracts; live persistence unverified |
| EDA | eda.py; file `/eda` GET/POST; typed configs/results/history/source fingerprints | Numeric/categorical summaries, missingness, distributions, correlation, outlier/anomaly paths exist; API journey blocked |
| Analytics | multi_dataset_analytics.py, schema_architect.py, ML/forecasting; `/api/v1/analytics/single-source/analyze` and related routes | Deterministic calculations/provenance implemented; no full API numerical acceptance |
| Dashboards | `/api/v1/dashboards`; dashboard_insights.py and validated rendering contracts | Empty save/read passed, generated chart not verified |
| Conversations | `/api/v1/chat/conversations`, message/stream/history routes | Create/reload and provider-error response passed; successful AI answer not established |
| Workflows | workflow_execution.py, task_execution.py, execution.py | Lifecycle/task IDs, budgets/retry/idempotency exist; crash/restart/concurrency acceptance incomplete |

Parser extensions: CSV, TSV, XLSX, JSON, Parquet, XML; not arbitrary `.xls`. Defaults bound rows (1,000,000), columns (10,000), XLSX expanded bytes (512 MiB), JSON estimated decoded bytes (256 MiB), XML size/depth/elements and profiling cardinality. Configurable guards are not performance guarantees. EDA contains finite-value handling, mean/variance/quantiles, Pearson/Spearman/covariance and categorical group summaries. Exact methods and route functions/lines are indexed in SYMBOL_INDEX.json and API_ROUTE_INVENTORY.json.

Unit/component receipts establish only the cases actually passed. Failed tests and guarded integration skips remain visible in TEST_BASELINE.md; LLM prose is not numerical verification. Cleaning requires explicit plan/confirmation, not an unapproved autonomous mutation. Error contracts distinguish invalid input, ownership, missing artifacts, provider/tool failure and budgets, but complete recovery is unverified.

Fresh migration failed; separate Base.metadata fixture was solely for component isolation and does not validate install/upgrade. PostgreSQL advisory upload locks independently reject SQLite. Deletion/recovery, interrupted upload, object/DB rollback, multi-user concurrency and all supported formats require isolated real-service tests. No destructive test touched existing data. Current .venv lacks declared Uvicorn, independently blocking actual HTTP launch.


Storage environment confirmation: both service-health/storage-initialization tests passed (2 passed in 8.47 s) when INSIGHTOS_RUNTIME was removed for the isolated mocked tests. The earlier two failures reflect the audit desktop-mode selection versus MinIO-mock assumptions; they are not confirmed MinIO defects. See storage_neutral.receipt.json. This does not negate the remaining native suite failures.
