# Dependency and Import Analysis

Generated: 2026-12-08T20:00:27Z

- Target application imports were exercised by the complete backend suite.
- No missing exact source file was automatically copied or merged.
- Low-risk or pull candidates are listed only in `selective_pull_manifest.csv`.
- The 136 hash differences require feature-level import/caller/test comparison before merge.
- External infrastructure dependencies remain PostgreSQL, Redis and MinIO; Docker was not started.
