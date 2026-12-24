# Four-Model Request-to-Output Matrix

## Live direct Ollama evidence

| Model | Request | Result | Evidence |
|---|---|---|---|
| qwen3:1.7b | Explain Python recursion briefly | Passed | Direct live response in 284.919 s |
| qwen3:8b | Calculate P90 for sales | Passed | Live JSON selected `run_eda_analysis`, univariate, `sales`, percentiles `[90]`, in 258.731 s |
| qwen3:4b-instruct | What is P90 for sales? | Passed | Live response: `P90 for sales is 4.6.`; mean was not included |
| qwen3:0.6b | Show P90 for sales | Passed | Live P90 presentation response; no mean/extra metric |

The 4B live check was supplied explicit authoritative evidence P90=4.6 and mean=3.0.
Its output included only P90, covering the previously reported relevance issue.

## Controlled deterministic relevance

The `validate_requested_eda_relevance` guard rejects an interpretation that adds a
statistic outside the requested metrics. The P90-only test passes and rejects mean
as an extra finding.

## Remaining matrix cases

Not yet live-verified by a complete browser/application workflow:

- Correlation and missing values.
- Anomaly detection.
- Normalization and ETL.
- Follow-up context.
- Clarification and approval.
- Dashboard persistence.
- Full 4B-to-0.6B backend evidence chain.
