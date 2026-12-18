# Tokenization parity repair

Root cause: BatchEncoding is a mapping; comparing the custom token list directly with that mapping compares incompatible representations. input_ids must be extracted.

tokenizer_compat.input_ids accepts a flat integer list/tuple or Mapping[input_ids]. Tensor/array values are converted without dtype coercion and validated. Explicit batches require batched=True; nested single results, empty results, bool/float/negative IDs, missing keys and mixed shapes are rejected. No flattening, token removal or truncation occurs. require_exact_parity compares the full sequences and records lengths, first differing index and nearby token IDs on mismatch. Existing add_generation_prompt=False and enable_thinking=False settings and assistant masking remain unchanged.

| Model | Train | Validation | Held-out | Total |
|---|---:|---:|---:|---:|
| 8b | 270/270 | 30/30 | 30/30 | 330 |
| 4b | 240/240 | 30/30 | 30/30 | 300 |
| 0_6b | 240/240 | 30/30 | 30/30 | 300 |

8B first record: 922 custom tokens, 922 HF tokens, exact equality. Independently repeated with each actual model tokenizer and masking implementation. Both default list output and actual BatchEncoding from return_dict=True are compared directly for every record, independently of the compatibility helper. All package tokenizer/tokenizer_config hashes match their pinned values. No base model weights are loaded.

Local Transformers 4.57.3 differs from observed Kaggle 5.20.2. Actual Kaggle tokenizer API and runtime tests remain pending. Distribution extraction repeats these checks with original repository reads denied. See ACTUAL_TOKENIZER_RESULTS.json and FINAL_EXTRACTION_VERIFICATION.json.

Every split has zero overlength records and zero truncation. Full length distributions, target counts, percentiles and failures appear in actual_tokenizer_evidence/<key>/tokenization.json. Any failure denies completion of tokenization rather than permitting partial training.
