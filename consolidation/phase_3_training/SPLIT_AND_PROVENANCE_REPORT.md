# Split and provenance verification

The original split counts match 1,440/180/180 for 8B and 0.6B, and 720/90/90 for 4B. The preparation pass joined every original and transformed row to the historical identity register and recomputed its canonical JSON hash. It checked for cross-split sharing of record IDs, registered source groups and exact message sequences. All three collision reports are empty in `audit_results.json`. This check does not measure near-duplicate paraphrases.

All nine successor split entries have a verified file digest, count and non-null manifest SHA-256. The manifest includes the original release manifest digest and the hashes of the config and disposition ledger. Independent preflight read the files back and checked membership, accepted payload hashes, IDs, exact duplicate content and source-group isolation. Validation and held-out contain zero accepted rows in each package. Their empty-file digest is expected. They cannot support evaluation yet.

| Package | Successor manifest SHA-256 |
|---|---|
| 8B | `2a1a8fcfa39fa344edfdb3c511e5951bcb37129c47ec668d40674d64fa14c80f` |
| 4B | `df2d1be216398e79a77f86789d269f39d6f95324c2c3273f36076638ac0066a5` |
| 0.6B | `c773b01aca3317d103f9cc120d31a1dd184774c51f0664d1f65d047ef69dba54` |

The notebooks pin these manifests. Future package changes require regeneration. The training loader opens train and validation only. Final held-out evaluation follows checkpoint selection.
