# End-to-end workflow audit

Audit date: 2026-12-16. Current checkout; audit only.


No complete browser E2E passed. Real FastAPI TestClient routes used audit-local SQLite/filesystem data. Actual migration attempt failed. A separate explicitly labelled Base.metadata.create_all fixture allowed component checks; routes/locks were not mocked. HTTPS TestClient cookie handling does not establish browser security behavior.

| Journey | Starting point and actual path | Expected | Observed/status | Missing evidence |
|---|---|---|---|---|
| A First-time user | Empty DB → migrations; separately fixture → register/me/project/dataset/logout/login | Ready app and session | Fresh install BROKEN; auth PARTIALLY VERIFIED | Server/browser/bootstrap/reload |
| B Dataset | Auth fixture → project/dataset → existing repository CSV bytes upload | Stored parse/profile/preview | BROKEN HTTP503 PostgreSQL lock required | Real supported DB/store upload, preview, ownership/deletion |
| C EDA | B → normalize/quality/EDA/history | Persisted source-linked statistics | BLOCKED after upload | Numeric/category/correlation/anomaly API + reload |
| D Analytics | B → single-source deterministic sum | Verified result identity/provenance | BLOCKED after upload | Actual API calculation versus expected values |
| E Visualization | D → 4B evidence → 0.6B plan → validation/render | Real saved chart | BLOCKED; empty dashboard save/read passed only | Generated chart/edit/export/reload |
| F General AI | Fixture conversation → provider-error response/reload; separate runtime probe | Useful answer without ETL | PARTIALLY VERIFIED error/persistence; 8B timeout | Browser answer/follow-up/context |
| G Recovery | Unauthorized/logout, unavailable provider, migration/upload failure | Clear errors and resumable work | Immediate errors PARTIALLY VERIFIED | Restart/stream interruption/concurrency/idempotency/cancel |

Evidence: ISOLATED_JOURNEYS.json, ISOLATED_METADATA_JOURNEYS.json, MODEL_DIAGNOSTIC.json, command receipts/logs. Existing upload bytes come from backend/tests/integration/test_postgres_minio.py with SHA256 recorded; no new training dataset. `isolated_asgi_journeys` process exit zero is not success: its internal migration step is FAIL. Downstream checks blocked by upload were not counted as passes.

PostgreSQL/MinIO and durable checkpoint integrations require dedicated isolated services. They were not directed at existing user services. Missing environment is BLOCKED, not proof that the supported production stack fails. Component tests do not establish complete A-G journeys or a second Windows installation.
