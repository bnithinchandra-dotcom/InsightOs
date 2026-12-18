# Workspace Profile HTTP 401 Investigation

## Summary

The frontend requests `GET /api/v1/workspace/profile` to establish the signed-in
account before rendering the application. The request uses the shared `fetch`
API client with `credentials: 'include'`; authentication is a signed,
HttpOnly cookie session, not a bearer token.

The backend returns 401 when it cannot establish a valid authenticated
principal. The reported status by itself does not identify which authentication
check failed. The browser pages were not shared for this investigation, and no
live request, browser cookie, backend session record, or account state was
available to inspect. Therefore, the specific live-session cause and whether
the reported symptom is reproducible for a signed-in user remain unconfirmed.

No application code, configuration, session, credential, or database record
was changed. No service was restarted.

## Frontend call path

1. `frontend/src/main.jsx` mounts `<SessionGate><App /></SessionGate>`.
2. On mount, `frontend/src/SessionGate.jsx` calls
   `getLocalWorkspaceProfile(controller.signal)`.
3. `frontend/src/api.js` implements that function as a GET to
   `/api/v1/workspace/profile` through the shared `get`/`request` functions.
4. On success, the gate records the returned profile ID for subsequent API
   requests and renders the application. A 401 dispatches the session-expired
   event, clears the in-memory account and returns the UI to sign-in.

There is a second call site in `frontend/src/DataWorkspace.jsx`: when the
datasets/projects workspace mounts, it fetches the profile alongside the
project list. This is a separate initialization request, not a retry loop.

`frontend/src/main.jsx` uses React `StrictMode`. In development, React may
replay mount effects, which can initiate an extra request; the gate aborts the
first effect's request during cleanup. This is not a continuous loop. The
DataWorkspace call can also occur after the gate's initial call when entering
that part of the application.

## Client and sanitized request

The API client is the local wrapper in `frontend/src/api.js`, not a bearer-token
client. Its profile request is equivalent to:

```text
GET <configured API base>/api/v1/workspace/profile
Cookie: insightos_session=<redacted; browser-managed if present>
X-InsightOS-Account: omitted on the initial gate request
Authorization: omitted
fetch credentials: include
```

The in-memory account header is only added when `setApiAccount` has already
been set. The initial gate request has no account ID yet, so it relies on the
session cookie. Subsequent requests may include `X-InsightOS-Account`; the
backend checks it against the authenticated user's ID and rejects a mismatch.
That header is not itself an authentication credential.

The source establishes that `credentials: 'include'` is configured, but does
not prove that the browser actually sent a cookie on the reported request. The
request headers and cookie value were not available; no token or cookie value
was accessed.

## Cookie and origin settings

`backend/app/auth.py` issues the `insightos_session` cookie with:

- `HttpOnly`
- `SameSite=Strict`
- `Secure` by default; it is disabled only when
  `INSIGHTOS_SESSION_COOKIE_SECURE=false`
- `Path=/api/v1`
- no `Domain` attribute (host-only cookie)
- an eight-hour maximum age

The profile path is within the cookie path. The default Vite dev and preview
configurations proxy `/api` to the backend, so the browser can use a
same-origin URL. The API client can also use `VITE_API_BASE_URL`; the active
runtime value was not inspected. Backend CORS is configured to allow credentials
for explicitly listed origins, defaulting to `http://localhost:5173` and
`http://localhost:4173`. Deployment origin, HTTPS, proxy behavior, and runtime
environment values were not verified.

If a deployment uses a different origin, confirm that the browser is making a
credentialed request to the cookie's issuing host, the origin is allowed by
CORS, and the cookie's `Secure`/`SameSite` rules permit it. Do not relax those
rules without establishing that the deployment requires it.

## Backend route and exact 401 conditions

`GET /api/v1/workspace/profile` is defined by
`get_local_workspace_profile` in `backend/app/main.py`; its required
`AuthenticatedUser` parameter depends on `current_user` in
`backend/app/auth.py`. The route returns the authenticated principal's profile.

For this GET request, the dependency rejects with HTTP 401 and the generic
`authentication_required` detail when any of these conditions applies:

1. The `insightos_session` cookie is absent or not in the expected
   `<64-hex-nonce>.<64-hex-signature>` format.
2. The cookie signature does not match the HMAC calculated with the configured
   session secret.
3. The session digest has no corresponding `AuthSession` record, or the record
   has expired.
4. The associated user is absent, disabled, or has no password hash.
5. An `X-InsightOS-Account` header is present and does not match that user's ID.

An insufficiently configured session secret is a distinct HTTP 503 condition,
not the 401 described here. The CSRF/request-verification header is required
for unsafe methods, but not for this GET request.

The precise runtime condition cannot be distinguished from the generic 401
response. No backend logs, cookie presence, session row, expiry, or user/account
state were inspected.

## Comparison with other authenticated endpoints

The same API client and cookie credentials are used by `getProjects` for
`GET /api/v1/projects`. That backend route, dashboard routes, and normal chat
routes also require `AuthenticatedUser` (chat routes use the same authentication
dependency). There is no evidence from the available browser session that any
of these endpoints succeeds. A successful response from one would establish
that the session works for that request at that time, but the shared principal
and any supplied account header should still be checked.

The repository's security tests exercise missing/invalid credentials and
account-header mismatch as 401 cases. They also verify that authenticated
accounts are kept isolated. Tests were inspected but not run, to avoid any
possibility of using an externally configured test database.

## Impact, reproducibility, and conclusion

- **Current browser session:** Unknown. The eight open browser pages were not
  shared, so cookie presence, expiry, validity, and associated account could
  not be checked.
- **Reproducibility:** Not confirmed in the live browser. The code and tests
  establish that requests without a valid authenticated session are rejected
  with 401; that does not reproduce the reported failure for a valid,
  signed-in user.
- **Dashboard impact:** The initial SessionGate request gates the entire App,
  including dashboards. If it receives 401, the signed-out screen is shown and
  dashboard functionality is unavailable until authentication succeeds. The
  DataWorkspace call is an additional profile request on that workspace, not a
  dashboard-specific requirement.
- **Repeated requests:** No unbounded frontend initialization loop was found.
  Development StrictMode can replay effects, and DataWorkspace makes its own
  profile request when mounted. Whether these account for multiple entries in
  the browser console was not observable.
- **Root cause:** The rejection layer is established: the backend did not accept
  a valid authenticated principal for the request. The specific cause—cookie
  omitted or rejected, expired/revoked session, disabled/missing account, or
  stale account-ID header—cannot be selected from the supplied 401 alone.
  Therefore, this evidence does not establish a regression for an authenticated
  user. For a signed-out user, the response is expected.

## Recommended minimal next step

Before changing code or configuration, capture a sanitized browser Network
entry for the failing request: confirm whether the `insightos_session` cookie
was sent (record presence only, never its value), whether an account header was
sent, and the request origin/scheme. Compare its status and timing with
`GET /api/v1/projects` or another authenticated endpoint from the same page.
Then correlate the result with safe backend diagnostics for session expiry,
account status, and account-ID mismatch without logging credentials or cookie
contents.

If the cookie is absent, investigate the active origin/proxy and browser cookie
policy; if the session is expired or invalid, use the normal sign-in flow; if
the account header is stale, investigate account-state synchronization. Keep
the authentication dependency, user isolation, session expiry, and ownership
checks intact. No corrective change is recommended until one of these causes
is evidenced.

## Follow-up validation and resolution

On 2026-12-07, the shared browser was available for validation. Before
authentication, its profile request returned 401, as expected for a signed-out
session. The first sign-in attempt returned 503 because the serving backend had
no `INSIGHTOS_SESSION_SECRET` configured. A securely generated secret was added
to the checkout's ignored `.env`; its value is intentionally not recorded here.
Only the backend container was recreated to load it.

The next sign-in attempt returned 500. Sanitized backend logs identified the
database error `users.password_hash` does not exist. The database was at
Alembic revision `d4b8e3f21a67`, while the application head was
`c21c0f1e2a73`. The requested account had no row in the active database, so its
credentials could not authenticate an existing account. With explicit user
approval, the pending migrations were applied to head and a new account was
registered using the credentials already supplied by the user. No credentials,
session cookies, or secret values are included in this report.

After registration, the browser remained authenticated across a page reload;
`GET /api/v1/workspace/profile` returned 200, the backend health endpoint
returned healthy, and the application displayed normally. This confirms the
original 401 was the expected signed-out response, with the missing session
secret and unapplied schema migration preventing sign-in.

The user also opened the generated Sales Dashboard and changed its title, chart
color, background, and label colors through the dashboard editor. Those
presentation preferences are stored in account-scoped browser local storage;
the sample dataset and its underlying metrics were not edited.
