# Browser automation acceptance — 2026-12-18

The configured CUA surface reported `browsers: []`; the native helper's pipe was unavailable. The installed Chrome binary initially failed in the restricted process sandbox (`crashpad` and Mojo access denied). Chrome launched headlessly with a disposable profile under the approved escalated process context. A small local DevTools Protocol probe (`browser_probe.py`, installed `websockets`) connected to the real Vite page at `http://127.0.0.1:5173/`. No mocked frontend or screenshot substitute was used.

Observed in the rendered browser:

- Account creation and authenticated frontend/backend requests succeeded.
- Everyday Chat submission rendered an actual 1.7B answer.
- The Add data menu attached built-in `sample-sales.json`; sending performed real project/dataset creation, upload, normalization, conversation admission, and tool execution.
- A request naming nonexistent `sales` failed safely because this sample has `amount:int64`. The corrected `amount` request completed and displayed `P90 = 37`, with no mean in assistant prose. The Canvas initially exposed a generic mean card; a focused frontend correction now shows a P90 card instead. Browser refresh followed by History reopened the persisted conversation and P90 card.
- A real 8B ambiguous-change request displayed “Clarification needed” and its questions.
- A separate cleaning conversation displayed a real plan preview and Confirm button; clicking it produced a completed cleaned file.
- A controlled expired clarification checkpoint displayed “This request reached its time limit. Start a new request to try again.” The disposable database workflow persisted `workflow_deadline_exceeded`.

Genuine screenshots: [authenticated chat](browser_initial.png), [P90 in progress](browser_p90_in_progress.png), [P90 result](browser_p90_success.png), [history after refresh](browser_history_restored.png), [clarification](browser_clarification.png), [approval preview](browser_approval_preview.png), [approval completed](browser_approval_complete.png), [deadline failure](browser_deadline_failure.png). The screenshots are evidence of the states described, not a complete accessibility or viewport audit. UI approval and deadline states were tested against the live backend.
