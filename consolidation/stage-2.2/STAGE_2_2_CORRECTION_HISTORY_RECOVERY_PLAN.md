# Stage 2.2 Correction History Recovery Plan

## Verified artifact

`data/data2/correction_history.jsonl`

- Primary source: `C:\Users\NITHIN\Desktop\InsightOs\data\data2\correction_history.jsonl`
- Size: 134,316 bytes
- SHA-256: `6e8a381f60faacdb9ec4f4c25739b06d3334302ab7b0ebf68c7f301f74be34f7`
- Snapshot copy: `C:\Users\NITHIN\Desktop\InsightOs2\_preservation\primary-20261208T173808Z\data\data2\correction_history.jsonl`
- Snapshot copy: `C:\Users\NITHIN\Desktop\InsightOs2\_preservation\primary-20261208T174303Z\data\data2\correction_history.jsonl`
- Both snapshots match the source size and SHA-256.

Read-only parsing found 30 lines, 30 JSON records, zero malformed records, and zero duplicate `example_id` values. The file contains correction/audit fields such as `correction_status`, source/current asset hashes, `before`, `after`, and proposed corrections.

## Intended destination

The proposed destination is the same relative active path:

`C:\Users\NITHIN\Desktop\InsightOs2\data\data2\correction_history.jsonl`

This path is currently absent. No acceptance copy exists at the same path.

## Organization conflict

The file is currently classified as ignored/primary-only dataset/evaluation data. Existing Stage 2 disposition reports recommend preservation and explicitly warn against automatic movement. The target does not yet have a `data/data2` organization or a declared owner contract for correction-history provenance. Restoring it into active `data/data2` could imply it is current training evidence or authorized correction data; the content is audit history, not an approved dataset or fine-tuning artifact.

## Recommendation

**PRESERVE-ONLY / APPROVAL REQUIRED**

- Keep the exact primary and two snapshot copies unchanged.
- Do not copy the file into active application data now.
- If approved later, copy only after owner review and record a new destination hash.
- Add a preservation or provenance label that distinguishes audit history from training data.
- Do not merge it with the `dataset_v1` train, validation or held-out files.
- Do not use it to authorize, alter or regenerate any model training dataset.
