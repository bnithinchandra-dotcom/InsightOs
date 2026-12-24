# Source Environment Report

Inspection timestamp: 2026-12-08 23:06 to 23:21 UTC (read-only source inspection).

## Paths

- Primary: `C:\Users\NITHIN\Desktop\InsightOs`
- Acceptance: `C:\Users\NITHIN\Desktop\InsightOs\New folder\InsightOs-acceptance`
- Target: `C:\Users\NITHIN\Desktop\InsightOs2`
- Available disk before backup: approximately 163.61 GB free on C:

The target workspace was absent before this stage and was created only under
`C:\Users\NITHIN\Desktop\InsightOs2`. No source worktree was modified.

## Repository relationship

- Primary branch: `feature/langgraph-orchestration`
- Primary HEAD: `314640341e308bcaff6fefc415f0615d812fc695`
- Acceptance branch: `integration/langgraph-acceptance`
- Acceptance HEAD: `2007af24a80fde574c507de2b9946b490ee941c9`
- Merge base: `314640341e308bcaff6fefc415f0615d812fc695`
- Ancestry: primary 0 commits ahead, acceptance 7 commits ahead of primary.
- No submodules were reported.

## Source access

The primary contains approximately 7.323 GB of regular-file content in the complete
preservation pass, excluding the nested acceptance checkout. The acceptance checkout
contains approximately 171.80 MB. The primary source contains a large `.venv`
directory and other generated artifacts.

Source symlinks and junctions were not followed in backups. Reparse-point inventories
are recorded where enumerated. The source worktrees were not tested with migrations,
services, live inference, or database connections.

## Active runtime observation

Ollama and PostgreSQL processes were observed running. Redis/minio/uvicorn/vite
processes were not observed. These observations do not imply database contents,
connectivity, or service health. SQLite runtime locations under `%LOCALAPPDATA%`
and source `.venv` locations were checked; no source-contained SQLite database was
observed in the refresh scan.
