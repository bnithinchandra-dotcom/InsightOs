# Timeout Before/After Register

The complete inventory is in `TIMEOUT_BEFORE_AFTER.csv`.

Rule applied: every existing production operational timeout was increased by exactly
300 seconds or 300,000 milliseconds. Test-only timeouts are not production changes.

Excluded by purpose:

- Ollama keep-alive values: model residency, not request timeout.
- Retry delay and retry count: retry policy, not timeout.
- Poll intervals and heartbeats.
- PostgreSQL `lock_timeout`: lock semantics, not changed.
- Authentication retry windows and leases.
- Resource limits and cache limits.

Upstream/downstream alignment:

- Vite upload timeout 20 minutes; API proxy 21 minutes.
- Browser maximum 10 minutes.
- Agent analytical 20 minutes.
- Workflow task maximum 10 minutes.
- PostgreSQL pool and statement budgets exceed local workflow work.
