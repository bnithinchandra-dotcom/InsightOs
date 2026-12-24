# Desktop security compatibility

## Current security contract

**VERIFIED** from `backend/app/auth.py`, `models/user.py`, `authorization.py` and the previous security verification. Argon2id accounts, HMAC-SHA256 nonce verification, a server-side digest and eight-hour expiry, and actual account state determine the principal. Cookies are HttpOnly, Secure by default, SameSite=Strict and scoped to `/api/v1`. `X-InsightOS-Request` is required for mutations. `X-InsightOS-Account` detects mismatch and cannot grant identity. `main.py` uses explicit CORS origins and no-store API responses. Data inherits the project owner. Conversations and workflows carry explicit ownership. A checkpoint is resolved through an authorized workflow; a thread ID alone grants nothing.

## Transport decision

| Candidate | Compatibility and risk |
|---|---|
| Webview direct to loopback HTTP | **UNVERIFIED** for the packaged origin and browser policy. Tauri on Windows can use an app origin such as `http://tauri.localhost` or its HTTPS variant depending on configuration. FastAPI loopback has a different host. Cookie host scope, schemeful same-site classification, WebView2 policy and mixed-content behavior can defeat sign-in even with credentialed fetch and an exact CORS entry. A port changes origin and does not isolate cookies by itself. [Tauri configuration](https://v2.tauri.app/reference/config/). |
| Same-origin HTTPS app server | Can preserve browser cookie behavior, but adds endpoint trust and certificate provisioning, static asset serving and local web exposure. Would require per-launch capability handling and a WebView2 trust proof without installing a system trust root. Use as a contingency only after a separate threat review. |
| Scoped Tauri IPC with native cookie handling | **PROPOSED**. Renderer requests typed app operations. Rust holds the credential and talks to FastAPI over loopback with a pinned per-launch TLS endpoint and separately authenticated channel bootstrap. Session defaults and server authorization remain intact, and browser development keeps same-origin cookie transport. Requires a D1/D2 proof of cookie parsing, login/logout, account switch, long-running calls and imports. [Tauri capability model](https://v2.tauri.app/security/capabilities/). |

The native jar accepts the signed cookie only from the pinned API endpoint, enforces host/path and max-age semantics, and sends it only to that endpoint. Retain backend request verification on mutations; Rust sets the verification header for validated commands. Use in-memory sessions initially and require sign-in after application exit. A future persistent login requires explicit approval, per-user DPAPI protection and revocation tests. Renderer receives the profile and status only. Avoid generic HTTP proxy commands, raw credential headers, path or URL forwarding and unrestricted filesystem commands.

## Threat controls and acceptance

| Threat | Proposed control and pass condition |
|---|---|
| Port discovery, local clients and forged user headers | Bind to literal loopback; exact endpoint/Host allowlist, pinned TLS, random per-launch application capability passed via inherited handle, never argv, renderer or logs. Require it for readiness and all desktop operations. Requests with either an absent bridge capability or absent/invalid account session must fail before DB or object access. |
| DNS rebinding and browser-origin requests | No trust in localhost or Origin by itself. Reject foreign Host/Origin in applicable paths and do not expose credentialed CORS to arbitrary sites. Browser command triggers remain scoped to the local main webview. Test foreign origin, rebinding, OPTIONS and unsafe operations using staging fixtures. |
| Malicious renderer or remote content | Package local assets, production CSP and least-privilege per-window capabilities. Keep external link navigation out of privileged webviews. IPC validates operation, length, nested IDs and window/session generation. Compromised renderer can act within the active user's authority; treat XSS and untrusted data rendering as release blockers. |
| Account switching and windows | Initially one privileged window. If more are added, require a single account generation or isolated window jars. Invalidate old requests, clear state and downloads, rotate/revoke session on sign-out and propagate expiry. Check a stale response cannot repaint a new account's workspace. |
| Transport secret exposure | Protect the persistent HMAC key and database credentials with per-user Windows ACLs and DPAPI where appropriate. Use inherited handles or protected local IPC for bootstrapping, generate ephemeral transport credentials separately, scrub both from diagnostics. An administrator or same-user malware able to read process memory/data is outside the API isolation boundary. |
| Storage bypass and checkpoint hijack | Keep DB and storage private to the application OS account. Maintain all parent checks before reads, writes, downloads, tool calls or recovery. Pre-authorize file selection through a bounded handle and surface an authorized Save As destination. Regression must replay both users' positive and reciprocal negative tests, including mixed nested IDs and no object/checkpoint access on denial. |

**BLOCKED** for production pending a transport prototype, native capability/secret threat review and dual-user verification in the actual WebView2 runtime. Shared physical Windows sign-ins and OS administrators need a separate product isolation policy.
