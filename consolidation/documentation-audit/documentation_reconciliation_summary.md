# Documentation Reconciliation Summary

## Scope and method

Inventories are independent by worktree and include Markdown/documentation files
recorded in `documentation_worktree_inventory.csv`; dependency caches and
preservation copies are excluded. The audit analyzed 259
worktree/document entries across primary (51),
acceptance (86), and target (122).
The two generated summary/duplicate reports are excluded from the input inventory
to avoid self-referential findings; they are deliverables of this audit.
Cross-worktree copies are compared by relative path and SHA-256 rather than
treated as separate documents for similarity scoring.

The path checker uses suffix-boundary-aware references and resolves paths
relative to the document, worktree root, and known backend/frontend bases.
Path existence is not behavioral proof. Seven separate behavior checks compare
reported claims against code and available test/build evidence.

## Results

- Independent worktree documentation entries: 259.
- Distinct path/hash document versions analyzed for similarity: 149.
- Exact duplicate groups across different paths: 2.
- Similarity candidates at or above 0.65: 35.
- Correctly parsed path-reference occurrences: 1988.
- Path-resolution outcomes: {'EXACT_WORKTREE_PATH': 1771, 'EXISTS_ONLY_IN_OTHER_WORKTREE': 25, 'NOT_FOUND_IN_ANY_WORKTREE': 7, 'RESOLVED_ALTERNATE_BASE': 122, 'HISTORICAL_ARTIFACT_NOT_PRESENT': 24, 'HISTORICAL_OR_REMOVED_REFERENCE': 3, 'DEPLOYMENT_OR_CONTAINER_PATH': 8, 'RELATED_IMPLEMENTATION_CANDIDATE': 2, 'HISTORICAL_OR_MOVED_RELATIVE_REFERENCE': 3, 'EXTERNAL_VENDOR_PATH': 23}.
- Previously reported unresolved occurrences investigated individually: 135.
- Legacy unresolved investigation outcomes: {'PARSER_FALSE_POSITIVE_RESOLVED': 97, 'MISSING_HISTORICAL_CODE_REFERENCE': 2, 'HISTORICAL_OUTPUT_NOT_PRESENT': 12, 'GENERATED_REPORT_NOT_PRESENT': 1, 'FALSE_POSITIVE_MIME_OR_EXTERNAL_URL': 2, 'RESOLVED_ALTERNATE_BASE': 15, 'DEPLOYMENT_CONTAINER_PATH': 4, 'FALSE_POSITIVE_LOCALHOST_OR_EXTERNAL_URL': 1, 'RELATED_IMPLEMENTATION_CANDIDATE': 1}.
- Primary-only documentation paths absent from target: 22.

## Reconciliation decisions

No source or target documentation was deleted or overwritten. The pull manifest
recommends review-only copying of the two unique end-to-end technical
plan/acceptance documents; no copy was executed. Other primary-only historical,
training, and evaluation documents remain in the independently verified
preservation backup. Target documentation at same paths is retained, including
different-hash variants.

Similarity scores are review signals, not proof of duplication. Historical
evaluation runs and stage-specific implementation/security/test reports remain
separate evidence unless an owner approves consolidation.

## Behavioral verification limitations

The quota constants and user-facing cooldown text were compared directly with
the implementation. The three-hour dashboard cooldown conflicts with denial
copy that says "this week" and "next reset". Frontend tests/build were executed
successfully. Backend tests and disposable migration execution could not be
reproduced because pytest, SQLAlchemy, and Alembic are missing and package
installation was unavailable. Their previous pass claims remain unverified
historical reports. No live database, Docker service, model, or app server was
started.
