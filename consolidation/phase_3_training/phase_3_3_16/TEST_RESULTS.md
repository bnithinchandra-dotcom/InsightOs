# Test results

| Verification | Result |
|---|---|
| Local ordinary Python | 335 passed in 22.79s |
| Local optimized Python | 335 passed, 1 warning in 25.54s |
| Backend controlled-temp regression | 29 passed in 5.00s |
| Clean-extraction validation/tests | PASS; CLEAN_EXTRACTION_RESULTS.json |
| Actual installed Transformers class/source | 5.20.2 inspected; constructor/dataclass fields and warmup method recorded |
| New corrected-notebook Kaggle run | NOT_RUN |

Tests cover config nonmutation, actual installed source hashes, direct and equivalent warmup keywords, complete cosine warmup factors, expected step calculation, unknown/changed API denial, single/two-device evidence, separate memory, wrong identities/counters, missing/invalid/wrong-model/wrong-dataset/unapproved evaluation registers, default denial and protected bytes. No real Trainer, optimizer or scheduler is constructed.

The inherited suite was explicitly scoped to 8B and active support/notebook surfaces. TEST_SCOPE.json lists 12 specialist-only validator cases excluded because they require 4B/0.6B datasets outside this phase. CANDIDATE_TEST_RESULTS.txt preserves their initial missing-file failures and the missing historical compatibility-fixture issue; assertions were not weakened. The compatibility fixture was copied to baseline_metadata and final relevant tests rerun. This is a scope correction, not a claim that those specialist cases passed.

The controlled workspace temporary-directory backend rerun passed all 29 tests, including the export regressions previously blocked by sandbox ACLs. Backend source was not changed. Optimized pytest's assertion warning is retained; explicit production gate exceptions remain active under -O.

Clean extraction checks the detached ZIP hash, all payload hashes, original input ZIP/package integrity and every relevant test in normal/optimized Python while original repository source reads are denied (installed dependencies and the new extraction are permitted). Local source/class inspection uses Windows/Python 3.14/CPU Torch; it does not prove Kaggle Linux/CUDA compatibility.
