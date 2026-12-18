# 4B Provenance Decision

## Verified facts

- The current 4B package contains 900 JSONL examples and 45 declared synthetic table IDs.
- The 45 source CSV fixtures are absent from the current 4B directory and supplied dataset ZIP.
- The active repository's reference-EDA synthetic fixtures are a different fixture set.
- Embedded values in the 300 lift examples can be independently recalculated.
- The 150 Pearson skewness values match the formula after displayed rounding.

## Alternative A — Approve as synthetic, self-contained examples

The dataset can be treated as a synthetic teaching corpus whose embedded mean, median, standard deviation, lift, and p-value values are authoritative for the example.

Implications:

- Arithmetic and reasoning behavior can be trained.
- Source-row provenance cannot be claimed.
- The 45 CSV fixtures are not required for the self-contained arithmetic checks.
- The governance record must explicitly say that examples are synthetic and embedded values are the source of truth.
- The 300 lift examples still require correction.
- The 150 skewness examples require terminology review only.

## Alternative B — Require the original 45 CSV fixtures

The original source package becomes mandatory for source-level governance.

Implications:

- The 45 fixtures can be hash-verified and mapped to table IDs.
- Row counts, p-values, medians, missingness, and source-level claims can be independently checked.
- Training approval remains blocked until the original package is recovered.
- No replacement fixture may be fabricated.

## Alternative C — Quarantine

Keep the examples in a review-only corpus until a governance decision is made.

Implications:

- No training approval.
- Arithmetic checks remain usable for correction.
- Source provenance remains unresolved.

## Recommended governance decision

The current package can be used as a **synthetic, self-contained analytical reasoning corpus** only if the owner explicitly approves that governance interpretation. It cannot be approved as a source-provenance dataset without the original 45 fixtures.

For current training readiness:

- Embedded arithmetic is verified.
- Source provenance remains blocked.
- The 300 lift corrections require approval.
- The 150 Pearson skewness examples require terminology review, not unsupported-fabrication reclassification.
- Neither model is training-ready.
