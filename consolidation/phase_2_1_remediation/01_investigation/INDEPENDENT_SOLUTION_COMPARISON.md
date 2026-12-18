# Phase 2.1 solution comparison

| Problem | Proposed approach | Independently considered alternative | Selected implementation and reason |
|---|---|---|---|
| 8B contract | New envelope with deterministic adapter | Train directly to existing `SlimOrchestratorTurn`, then apply its runtime validator and backend-owned state | Direct runtime schema. A second envelope increases mapping failure modes; current production already consumes the strict Pydantic turn. Tool arguments and execution claims still require separate evidence review. |
| 4B claims | Extract every metric and reject unsupported claims | Reconstruct whole answers from deterministic calculations | Hybrid: independently verify the 450 known arithmetic corrections with Decimal, remove the 150 unsupported IQR values, and retain semantic review for other claims. Full reconstruction would erase useful explanation and could invent data. |
| 4B identity | Positional review manifest | Canonical row hash alone | Split, ordinal, source/candidate hash together. Hashes detect altered rows; ordinal preserves the historical ID binding. Neither proves an unavailable original source ID. |
| 0.6B provenance | Strict result-reference allowlist | Signed backend manifest | Existing runtime provenance checks plus prompt-relative grounding. A signature adds no evidence to an old synthetic prompt. All 1,800 remain unverified until trusted backend results are supplied. |
| Notebook preflight | Remove missing `row['id']` assumption | Three independent loaders | Shared invariant embedded in three self-contained notebooks: split, ordinal, canonical hash, exact package hashes and acceptance status. This detects reordering and alteration without native IDs. |
| Integration | End-to-end synthetic flow | Validate each boundary against production contracts first | Boundary-first contract checks. A fabricated end-to-end backend result would create false confidence; full fixtures await trusted deterministic results. |

The selected approaches favor verifiable constraints over acceptance counts. Where evidence is absent, the implementation retains the record and a machine-readable unresolved reason.
