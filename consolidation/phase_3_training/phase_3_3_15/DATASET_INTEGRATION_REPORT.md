# Dataset integration

8B authoritative runtime root: `/kaggle/input/datasets/nithinchandrab/insightos2-datasets-8b`. This Windows host has no Kaggle mount; its actual directory has NOT been inspected. The notebook inventories that exact root recursively before selecting any files. Missing root, missing/unknown manifest or multiple dataset manifests stops execution. No fallback root or substitute dataset is selected. Only the original 3.3.14 or rebuilt 3.3.15 pinned package manifest is accepted; a different legitimate layout is explicitly blocked pending inspection, not guessed. Known split names are used only after the package's manifest identity and full file inventory have been verified.

4B/0.6B Kaggle paths are not established by the inspected 3.3.12/3.3.14 packages. A historical hardcoded 0.6B bundle path in backend generation code is not evidence that the corresponding approved independent mount exists. INPUT_OVERRIDE must name the independent model package. The original and rebuilt package manifests are pinned, and the model key/revision/configuration must match. No 8B substitution is permitted.

The inherited 4B/0.6B packages are unapproved synthetic alternatives, as their original quality.json explicitly states. They are retained byte-for-byte for audit and tokenizer compatibility, not accepted as approved training data. Approved source integration for those models remains BLOCKED. No additional training datasets were downloaded and no training examples were generated.

Local splits: 8B 270/30/30; 4B alternative 240/30/30; 0.6B alternative 240/30/30. Original manifests are available in the prior phase and SOURCE_HASHES.json pins their hashes; rebuilt manifests retain parent hashes. All original data, config, lineage, quarantine and quality bytes are preserved. Per-record SHA256 inventories and independent contract results are in actual_tokenizer_evidence/<key>/. No records were added, removed, rewritten, reassigned or truncated. Hash verification, record identities, conversation duplicates and source-group leakage checks run for every split, with held-out data kept separate from train/validation.

Runtime dataset_inventory.json records the directory inventory, exact source manifest and digest, original manifest contents, resolved split paths, counts and quality/governance state. Technical integrity, tokenization, masking, contract acceptance, provenance and human/training approval remain distinct.

Original parent package manifests are copied verbatim in original_manifests/. Source dataset/review manifests remain preserved within each model package.

Local resolved inventories and full manifest/quality snapshots are in dataset_evidence/<key>/dataset_inventory.json. These paths document local package inspection only and are not Kaggle mount evidence.
