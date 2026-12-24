# Pass A — Local-First Storage Analysis

## Finding

The target contains a filesystem object-store implementation and initializes
it in desktop mode, but target and acceptance `backend/app/main.py` define a
local `get_storage_client()` that directly constructs MinIO rather than using
the shared storage factory. The primary `main.py` instead delegates to
`app.storage.get_storage_client()`. This is a concrete local-first upload
integration defect in target/acceptance: filesystem initialization/health
does not make the upload route use the same store. No upload was attempted in
Pass A and no MinIO service was started.

## Existing storage behavior

`backend/app/storage.py` exposes `get_storage_client()`. In desktop mode it
returns `FilesystemObjectStore` rooted at `INSIGHTOS_STORAGE_PATH` or the
application data directory; otherwise it returns a MinIO client. The
filesystem implementation offers MinIO-compatible operations used for buckets
and objects, including create/list/stat/get/put/remove. Upload writes go through
a temporary file followed by atomic replacement and metadata persistence.

Target `backend/app/storage_init.py` selects the shared filesystem factory in
desktop mode and initializes the configured raw, processed, and exports
buckets through that client. Target `backend/app/service_health.py` also uses
the filesystem factory for desktop storage health. However, the target
upload-route helper in `backend/app/main.py` directly constructs MinIO; the
acceptance version does the same. In contrast, the primary `main.py` imports
the shared factory as `create_storage_client` and its local wrapper returns
that factory. This comparison makes the target/acceptance route mismatch
verified, rather than a general uncertainty about all three worktrees.

Target desktop health also returns `True` for Redis without connecting to a
Redis service. The storage and Redis health statuses therefore must not be
interpreted as proof that the route's MinIO client or Redis is operational.

The source comparison found upload routes in target and acceptance use their
own MinIO client factory, while the primary route uses the shared factory.
The HTTP storage health result during desktop smoke checked the filesystem
store and therefore did not prove that uploads can be stored, read, or deleted
through the target API. Earlier health output also labeled storage as `minio`;
do not treat that label as proof of a running MinIO server.

## Recommended design direction

Unify storage dependency resolution at the application boundary: initialization,
health checks, upload, download, processed-object reads, and deletion should
receive the same `get_storage_client()` abstraction (or a single injected
provider built from it). Avoid independently constructing MinIO clients inside
routes. Keep the MinIO implementation for configured server deployments and
the filesystem implementation for desktop/local mode. Make storage selection
explicit and observable without exposing credentials.

Do not change storage policy or code in this pass. Before implementation,
confirm whether direct MinIO use in any route is an intentional production-only
constraint; if so, represent it as a clear mode guard and ensure local routes
select the filesystem backend rather than returning misleading success.

## Tests that would establish correctness

1. **Shared-factory route test:** with desktop runtime and a temporary storage
   root, initialize buckets, call the actual upload route, then read the
   uploaded bytes and metadata through `get_storage_client()`. No Docker,
   MinIO, or external service.
2. **Round-trip lifecycle:** upload raw file, read it back, list it, remove it,
   and verify both object and metadata disappear; include nested keys, empty
   files, declared-length mismatch, and duplicate overwrite behavior.
3. **Restart persistence:** instantiate a second client at the same temporary
   root and confirm the stored object remains available.
4. **Database/storage consistency:** verify uploaded file metadata points to
   the object key and owner; failed object write must not leave a successful
   database record, and failed database commit must not report a successful
   upload.
5. **Mode parity:** retain tests for MinIO-backed production mode with a
   mocked client, but separately assert desktop mode does not instantiate
   MinIO for any upload/download route.
6. **Security/path coverage:** enforce owner authorization and key/path
   traversal rejection at API and storage layers.

Existing filesystem-store unit tests do not alone prove the API upload routes
use that store. The prior audit also recorded a failed forced-desktop test run
in two MinIO-mocked storage initialization/health tests, followed by a passing
default-runtime suite. Keep those runtime distinctions explicit.

## Evidence classification

- **Verified in source:** desktop factory selects `FilesystemObjectStore`;
  target initialization and target storage health use that factory.
- **Verified by direct source comparison:** target and acceptance upload
  routes construct MinIO directly; primary upload routes delegate to the
  shared storage factory.
- **Verified in target source:** desktop Redis health returns `True` without
  connecting.
- **Verified in prior service smoke:** temporary SQLite/local services returned
  HTTP 200 on health routes; no actual file was uploaded.
- **Unverified:** a complete desktop upload/download round trip, production
  MinIO behavior, and transaction compensation.

No file or service was changed or started in Pass A.
