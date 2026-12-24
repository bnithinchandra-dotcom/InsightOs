# Authentication and authorization design

## Session identity

Before this change, a one-time local profile implicitly identified every request. InsightOS now creates independent password accounts through `POST /api/v1/auth/register` and signs in through `POST /api/v1/auth/login`. Passwords are stored as Argon2id hashes. Registration reserves the original account email and cannot attach credentials to an existing profile. Login and registration share a per-process concurrent hash cap and attempt limit.

The credential is an opaque random nonce authenticated with HMAC-SHA256 and delivered in an HttpOnly, Secure, SameSite=Strict cookie scoped to `/api/v1`. The server stores only its SHA-256 digest, expiration and user foreign key. Each protected request verifies token format, signature, session lookup and expiry and resolves the actual enabled user from PostgreSQL. JWT, bearer storage, refresh tokens and public password reset are outside this design. The eight-hour session can be revoked by signing out, or by disabling the account. Signing in rotates the browser's prior session. Credential request validation returns generic errors without echoing input.

The FastAPI `AuthenticatedUser` dependency supplies a small immutable principal. Cookie-authorized mutations require `X-InsightOS-Request: 1`. Login, registration and logout also require the header. CORS uses exact origins and the server returns `Cache-Control: no-store` for versioned API responses. The optional frontend account header can reject mismatched browser tabs but cannot grant identity. Clients should use one HTTPS origin for the SPA, API and authenticated downloads.

## Ownership map

| Resource | Owner and enforcement |
|---|---|
| User and auth session | Account identity is verified per request. Session references the account and cannot be reassigned via the API. |
| Project | Existing `projects.user_id` foreign key. Project queries select by the authenticated owner. |
| Dataset | Inherits the project owner. The common project/dataset guard runs before reads, upload, analytics, storage access and deletion. |
| Dataset file and source object | File belongs to a dataset. File lookups constrain both dataset and file IDs. A MinIO object key is an internal identifier and grants no API access. |
| File profile, normalization and quality results | Stored on the file record. Read and mutation checks inherit dataset and file ownership. |
| EDA, preprocessing and schema analysis | Persisted child rows are selected under the authorized dataset and, where present, the authorized file. Processed downloads additionally require a completed record and stored artifact. |
| Analytics, reports and forecasts | Sources are checked across every selected dataset and file. Workflow results belong to the workflow owner. Reports either return authenticated results or persist under a workflow/dashboard with checked evidence. |
| Conversation and messages | Conversations carry `owner_user_id`, even for unscoped threads. Messages inherit it. Parent project and dataset ownership are rechecked where present. |
| Workflow, execution and task | Workflows already have a non-null owner FK. Tasks and dependencies inherit it. Retrieval/recovery check the workflow owner and bound parent resources. |
| LangGraph checkpoint | Internal PostgreSQL checkpoint storage when configured, with injectable test doubles. Runtime thread IDs use the server-created workflow ID. There is no standalone checkpoint HTTP route. HTTP recovery authorizes the workflow before calling the checkpoint store. |
| Dashboard and saved chart/report definitions | Dashboard owner FK. Definition creation and saving evidence resolve all source ownership and validate references. Retrieval, presentation updates and deletion use the same dashboard owner guard. |
| Redis, rule catalogs and health probes | Redis currently has no user-specific keys in audited code. Catalogs require a session. Probes have no user data. |
| Notifications and standalone saved configurations | No user-owned notification or generic saved configuration endpoints were found. Built-in sales sample presentation preferences are scoped by account in browser storage. |

## Identity through execution and storage

Request handlers pass the principal directly to authorization helpers. Chat constructs agent context from the verified owner and checked source. Built-in tools reconstruct a scoped principal from this internal context and pass it into the existing API services. Model and frontend arguments cannot set that context. Workflow scheduling and recovery use the persisted owner and validate sources before performing work. No process-global current user or local-profile fallback is used.

MinIO raw and processed objects are streamed through authorized API paths. There are no presigned URLs or public bucket policies in the application setup. The scratch integration used private buckets. Local processing uses server-managed temporary files with existing upload-name and resource-limit checks. Source checksums and deterministic provenance are preserved. Storage, the checkpoint schema and Redis must remain private infrastructure behind the API.

## Migration and rollout

Alembic revision `e71b92af460c` adds the credentials/session schema and indexes conversation ownership. It fills a conversation owner only if project-derived ownership agrees and there is no contradictory workflow owner. Standalone and ambiguous legacy conversations stay in the database and are excluded from authenticated results until an operator verifies the owner. Existing users remain credentialless until individually provisioned. The service does not infer ownership from the presence of a single user.

For an approved release, snapshot and review the database, run the revision on staging, review rows with nullable conversation owners, and verify the owner inventory with the account holders. Configure a randomly generated `INSIGHTOS_SESSION_SECRET` of at least 32 bytes and keep `INSIGHTOS_SESSION_COOKIE_SECURE=true` under HTTPS. Supply an exact `CORS_ALLOWED_ORIGINS` list for any permitted alternate frontends. Configure ingress protection for registration/login and keep infrastructure ports private.

After validating ID and email out of band, a database operator can set the first password for a legacy account using the backend module path and `python -m scripts.provision_legacy_account --user-id <id> --email <reviewed-email>` from `backend`. The script verifies the identifiers, prompts without echoing the password, and refuses disabled or already provisioned users. Operational execution against a live database requires separate approval. Staging should also exercise restored-backup behavior, same-origin browser downloads, and expiry/logout through the actual ingress.
