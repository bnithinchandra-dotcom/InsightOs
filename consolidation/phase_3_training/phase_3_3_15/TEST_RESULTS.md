# Test results

Local normal: **1037 passed**. Local optimized: **1037 passed**, with the expected pytest warning about optimized assertions. See test_results.txt and optimized_test_results.txt for details, and FINAL_EXTRACTION_VERIFICATION.json for isolated validate/normal/optimized/actual-tokenizer subprocess results. The independent run extracts every model ZIP, denies reads from the original repository except installed dependencies and the new extraction, and verifies package byte hashes and datasets before testing.

Tests cover strict BatchEncoding/list/batch shape compatibility, invalid types, special tokens, genuine mismatches, protected manifest and split identities, no source-group/conversation leakage, record/config preservation, pinned model roles/revisions/LoRA, masks/collators and lifecycle/security rejection across three code surfaces. Actual tokenizer evidence separately covers every original record for every model.

Backend regression: 26 passed, 3 failed due host WinError 5 on tempfile.mkdtemp export staging directories; see backend_test_results.txt. These regressions are not claimed passed. No backend implementation was changed. Early candidate test failures (missing inherited evidence, obsolete notebook cell indexes and restricted pytest temporary roots) were corrected in the final verification harness; they are not model-runtime evidence.

No actual Kaggle or GPU test was run. Independent local verification cannot replace that evidence.

The clean harness first expands all three nested input ZIPs before standalone validation. This ordering was corrected after a candidate standalone check found missing unextracted inputs; final results are recorded separately.
