# Stage 1 Exceptions and Risks

- PostgreSQL and Ollama processes were active. No database or model operation was
  performed.
- The primary inventory includes a 7+ GB `.venv`; hashing and inventory are slow
  and were still running at the close of the initial inventory call.
- The initial primary backup excluded the whole `New folder` sibling once due an
  overly broad robocopy exclusion. This was not destructive and was followed by a
  corrected primary backup that excluded only the nested acceptance checkout.
- No source code or source Git state was changed.
- No migration was executed.
- No test suite was represented as passed.
- No live service or external storage was queried.
- Backup completeness for ignored, inaccessible, or locked files is subject to
  robocopy output and the final source-vs-backup comparison.
- Backup SHA-256 manifests must be completed before a backup is considered
  independently verified.
