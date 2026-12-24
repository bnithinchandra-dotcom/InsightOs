# Frontend live acceptance

Vite was started from the existing frontend source with `VITE_API_PROXY_TARGET=http://127.0.0.1:8000`. `curl.exe` returned HTTP 200 for `http://127.0.0.1:5173/` and for `/health` through the Vite-to-FastAPI proxy. This proves the frontend server and proxy were reachable; it does not prove rendered UI states.

Actual browser inspection was attempted through the configured browser/computer-use surfaces. The browser surface returned `No browser is available`; the native computer-use helper returned `failed to connect native pipe: The system cannot find the file specified`. Therefore login, dataset selection, chat submission, live statuses, clarification and approval UI, refresh/reconnect behavior, narrow viewport, and screenshots could not be verified. No screenshots or accessibility acceptance are claimed. The baseline frontend unit suite (139 passed), build, and lint are not substitutes for this live browser gate.
