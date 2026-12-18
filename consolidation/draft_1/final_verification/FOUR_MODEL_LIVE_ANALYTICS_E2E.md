# Four-model live analytics E2E

**Result: NOT VERIFIED. Draft 1 remains INCOMPLETE.**

The local Ollama API and configured model tags are available. Real 1.7B Everyday Chat and 8B orchestrator requests ran. PostgreSQL, Redis, MinIO, FastAPI, and Vite were reachable through isolated verification services. The real 8B clarification continuation failed with `request_stage_invalid`: it proposed a tool and specialist handoff together and remained invalid after one safe repair. This is a live planning-contract failure, not a model-unavailable condition.

The isolated verification database has one dataset record but **zero Ready files** (`SELECT count(*) FROM dataset_files WHERE status='Ready'` returned 0). The required P90 request specifies an actual numerical column and authoritative deterministic engine record. No approved ready file was selected, and no training artifact or fabricated analytics result was created. Under the requested sequencing rule, the failed live continuation and missing ready file block the complete four-model workflow. No 4B analytics interpretation, 0.6B presentation, deterministic P90 execution record, numerical value, persisted analytics result, or frontend result is claimed.

Future acceptance requires an approved application dataset/file, a passing 8B planning contract, actual registered P90 engine execution, verified 4B/0.6B handoffs, final response validation, persistence and replay evidence. The separate 1.7B Everyday Chat path must remain outside that analytics chain.
