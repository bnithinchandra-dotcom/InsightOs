# Tokenization and loss masking

| Model and tokenizer ID | Revision used for both | Accepted sequence lengths | Supervised tokens |
|---|---|---|---|
| Qwen/Qwen3-8B | b968826d9c46dd6066d109eabc6255188de91218 | 495, 193 | 366, 76 |
| Qwen/Qwen3-4B | 1cfa9a7208912126459214e8b04321603b3df60c | 102 | 15 |
| Qwen/Qwen3-0.6B | c1899de289a04d12100db370d81485cdf75e47ca | 662 | 348 |

The snapshot tokenizer JSON SHA-256 is `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` for all three. The exact Jinja template SHA-256 is `a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8`. The small-model cache needed two tokenizer files downloaded at its pinned commit. The other two tokenizers were already available.

The preprocessor renders the pinned Qwen template, encodes the entire conversation once and maps offsets to assistant content and its closing token. System, user, assistant headers and the empty thinking prefix receive -100. Decoding each supervised span reproduced the full assistant content and im_end, including the structured tool proposal. Verified token IDs are im_start 151644, im_end 151645 and endoftext 151643. The trainer specifies right padding with label -100, no packing and rejection of overlength input. The Kaggle collator and optimizer have not run.

The full historical distributions are in `historical_lengths.json`, including min, median, nearest-rank P95, max and overlength counts for each split. Training medians were 354 for 8B, 313 for 4B and 2,845 for 0.6B. Every historical presentation record exceeded 2,048 tokens, with a maximum of 3,459. Neither of the larger models exceeded its configured limit. Rebuild presentation examples with bounded backend evidence or measure a longer context on hardware before admitting them.
