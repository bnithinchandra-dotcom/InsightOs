# Tests

| Verification | Result |
|---|---|
| Normal audit suite | 673 passed in 1.61s |
| Optimized audit suite | 673 passed, 1 warning in 1.59s |
| Fresh tokenizer/mask/collation/BatchEncoding | 330/330 PASS |
| Relevant backend regressions | 1 failed, 134 passed, 2 warnings, 37 subtests passed in 3.91s |

Tests independently check every record identity/disposition/parent target; every actual schema/shape/mask result; coverage/risk/provenance consistency; duplicates, split/target preservation, false review defaults, evaluation-gate rejection, deterministic audit output, no mutation and source drift. An in-memory repeated reference to an existing row is a negative duplicate-detector control, not new training data. No real model generation or trainable object is used.

One backend blocker remains: DatasetEngineToolTests.test_end_to_end_lifecycle_preparation_and_persisted_handoffs expects an empty mock resident-model set but qwen3:0.6b remains. The current router uses release_after=(ollama_keep_alive_seconds==0), whereas test settings leave the field default. Deciding whether policy or test should change requires separate review. Neither source nor assertions were modified. BACKEND_INITIAL_REGRESSION.txt is retained; isolated import-pinned rerun reproduced 134 passes, one failure and 37 subtest passes. It is not a temporary-directory permission failure.

An initial audit test exposed a verification-reader issue: the saved API result has a text prefix and was absent from the frozen plain-dict list. The notebook/baseline were preserved. verify_notebook_evidence.py now derives a separate hash-linked KAGGLE_EXECUTION_AUDIT.json, and the test checks that receipt. Final normal/optimized suites were rerun; no test was omitted. Optimized pytest's warning is retained.

Evaluation-search access issues and the two unrelated source drifts are recorded, not marked passed. The local tokenizer uses the pinned cached files. Kaggle claims concern submitted saved evidence only, not an execution performed by this audit. No generation evaluation, training or checkpoint ran.
