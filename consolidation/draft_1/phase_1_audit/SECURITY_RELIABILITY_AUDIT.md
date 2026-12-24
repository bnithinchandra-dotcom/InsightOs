# Security and reliability

Audit date: 2026-12-16. Current checkout; audit only.


Authentication exists: Argon2 password handling, session nonce signing with a configured secret, database nonce digest/expiry/revocation, disabled-user checks and bounded login work. Cookie defaults are HttpOnly, Secure, SameSite=strict and path /api/v1. Mutation requests require X-InsightOS-Request=1; authenticated account mismatch checks and private no-store response headers are implemented. `authorization.py` checks project/dataset ownership and masks inaccessible resources. Older README claims of no authentication are stale. These controls are implementation evidence, not a penetration-test pass.

| Area | Evidence and result | Remaining verification |
|---|---|---|
| Auth/session | Real register/me/logout/login, unauthenticated rejection in isolated fixture | Expiry/key rotation, browser cross-origin/cookie, brute force across processes |
| User isolation | Ownership helpers and workspace tests | Two actual browser users across file/chart/conversation/workflow references |
| CSRF/CORS | Custom mutation header, cookie constraints, allowed-origin configuration | Real deployment origin/credentials/preflight; same-origin compromised script is separate risk |
| File/parser | Extensions, expansion/depth/decoded-byte limits, defused XML and typed parser errors | Real service malicious/large files, cancellation and storage cleanup |
| Filesystem | Object key/bucket validation, resolved-root checks, temporary atomic replacement | Symlink/race and crash boundary tests; multi-file+DB atomicity not proven |
| Model/tool boundaries | Registry, schema/reference/claim validation, budgets and deterministic engines | Prompt injection, conflicting evidence, unsupported statistics, cross-account tool references |
| Deployment | Compose data service/API ports generally loopback; frontend dev/preview serves broadly | Production origin/host binding, firewall, default dev credentials provisioning, static serving |
| Secrets/logging | .env values never copied except allowlisted public model settings; receipts redact known secret env values | Release secret generation/storage/rotation and full support-bundle review |
| Lifecycle | Workflow states, idempotency/locks, failure cleanup exist | Real concurrency, restart/resume, fault injection, backup/restore |

Do not mark Secure-cookie use on local HTTP automatically broken: browser handling includes localhost exceptions and requires actual testing. See [MDN Set-Cookie](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie). TestClient used an HTTPS base; it is not browser proof. Do not weaken cookie flags to make an untested launcher appear functional.

No confirmed critical exploit or demonstrated existing-data loss is claimed. Fresh bootstrap/core usability P0s are confirmed. Crash inconsistency is a suspected reliability risk. Current endpoints/configuration are developer-oriented; no production security certification follows. Existing user databases, storage, models and dataset approvals were not changed. Tests use disposable audit-only databases/objects; no destructive recovery tests were performed.
