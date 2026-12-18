# Performance validation report

## Measurements and evidence

The benchmark and provider suite used mocked transports and synthetic workload fixtures. It passed 56 tests and 19 subtests. The Windows telemetry-only command wrote three snapshots under `backend/artifacts/evaluation-results/qwen3-live-benchmark/telemetry-check-20261206T072304Z-80f28f79/telemetry_diagnostic.json`. Its three checks passed for distinct commit headroom, distinct pagefile usage, and explicit unavailable metrics. It did not measure model performance.

| Metric | Source and interpretation |
|---|---|
| Request and queue latency, retry delay | Router telemetry and benchmark wall clock. Per-case values and group means are available. |
| Load, prompt evaluation, generation and provider total | Ollama response durations converted from nanoseconds where supplied. A multi-stage handoff can contain several serial model calls. |
| Input/output tokens and throughput | Provider counts and output tokens divided by generation seconds when measured and positive. |
| RAM and CPU | Sampled available host RAM, Windows commit/pagefile or Linux cgroup where available, and Ollama process CPU delta as a percentage of machine capacity. Missing CPU samples remain unavailable. Minimum sampled free RAM is distinct from peak model memory. |
| P50 and P95 | Nearest rank by model/workload over valid completed latencies. P50 uses at least one sample. P95 requires 30. Invalid, negative, boolean and non-finite values are excluded. |
| Errors | Count attempted failures divided by completed plus failed attempts for each workload. Report quality-contract failures, safety aborts and skips separately and disclose any partial run. |

The benchmark writes schema-versioned JSON, environment metadata, CSV comparison and Markdown summary. The six workload families are task classification, business summary, structured presentation, analytics planning, complex business reasoning and a typed specialist handoff. Model registry eligibility determines coverage by tag, and the handoff uses synthetic evidence.

## Changes and safety policy

The CLI enforces available physical RAM of at least the greater of 4 GiB or installed model bytes converted to GiB plus 2 GiB. `--min-free-ram-gb` can raise the floor. Missing model size, missing or invalid available RAM, insufficient RAM and existing severe pressure gate inference. RAM is checked at initial admission and before every workload repetition. The existing monitor samples during work and stops subsequent workloads on severe pressure. Its severe checks include free RAM below 0.5 GiB, physical load at least 98%, and Windows commit or pagefile pressure where available. Monitoring does not interrupt an in-flight provider call. Timeout and lifecycle handling govern that call. The threshold is a conservative estimate and does not predict model working-set size.

The benchmark uses loopback Ollama on port 11434 and exact installed tags. It checks residency before and after cases, uses one model and serial calls, and sets `keep_alive=0`. The process lock does not cover unrelated Ollama clients. Exclusive use of the endpoint is a precondition.

## Procedure pending explicit approval

From the acceptance root, activate the acceptance Python environment. Check the installed tag and idle residency using `ollama list`, `ollama show --verbose qwen3:8b` and `ollama ps`. Ensure no other Ollama client is issuing work, and use synthetic fixtures only. Review the available RAM and the diagnostic above. Allow the script to enforce the per-case gate without lowering the configured threshold. The benchmark uses the configured provider timeout bounded by the applicable task profile. The settings default is 30 seconds. If that proves too short, record the timeout and obtain approval for a separate, documented benchmark timeout before repeating.

```powershell
python backend/scripts/benchmarks/qwen3_live_benchmark.py --screen --model qwen3:8b --prompt-variant optimized --min-free-ram-gb 4
```

Review readiness, safety flags, per-case errors and validation, before/after residency, and telemetry coverage. Stop if the endpoint or inventory is unavailable, the model is missing, RAM fails admission, severe memory pressure or sustained paging occurs, a resident model appears, unload fails, or screening yields timeouts or incorrect outputs. Save the partial artifacts, let a bounded in-flight call finish, and verify residency using `ollama ps`. A successful CLI exit alone does not establish that any inference was completed.

After a passing screen, request separate approval for the baseline run.

```powershell
python backend/scripts/benchmarks/qwen3_live_benchmark.py --repetitions 30 --model qwen3:8b --prompt-variant optimized --min-free-ram-gb 4
```

Compare the same model with `--prompt-variant baseline` only after baseline timing is established and that comparison is approved. Record commit plus dirty patch provenance, fixture hash, runtime and model digest, RAM and CPU conditions, scoring outcomes and sample sizes. Keep temperatures, task budgets and concurrency comparable. Live inference and live performance values are pending.

## Prompt, routing and scheduling audit

Versioned BI profiles and bounded context govern role prompts. The route, inspection, analytics and presentation instructions overlap on evidence and output constraints, which apply at distinct stages. Persisted metadata is assembled in the inspection handoff and selected by scope. Audit live prompt-token and model-call counts by stage before reducing repeated context, schema metadata or history. Router precedence permits an intentional configured default when a role override is absent. Missing Ollama models have a provider error, and registry checks block ineligible tags. Use per-role status and model identifiers in telemetry to audit the effective model. Assignment changes need a versioned rollout and comparable quality evidence.

The generation lock provides deadlines for queue waiting and records wait time. It is process-local, with no explicit queue capacity or deduplication. Observe saturation and cancel behavior under approved load before choosing capacity or an explicit busy response. Validate cancellation while queued and during provider I/O, including cleanup. Keep production resource admission distinct from benchmark admission. Cache reuse would require user identity, permissions, dataset version, parameters, model and prompt versions and reliable invalidation.

## Streaming plan

InsightOS currently requests buffered Ollama responses and reports streaming as unsupported. Ollama's REST API supports streaming chat chunks with tool calls. [Ollama streaming documentation](https://docs.ollama.com/capabilities/streaming).

Prototype a cancellable NDJSON reader in the existing transport. Accumulate content and complete tool calls in order, use final-frame telemetry, and handle premature close and transport errors. Keep the generation lease until transport cleanup finishes. Allow validated progress events while accumulating structured content. Gate final analytical text behind the same claim and artifact validation as buffered responses. Test tool round trips, deadlines, disconnects, retry boundaries and no replay after checkpoint recovery before a scoped live test. No provider dependency was added.
