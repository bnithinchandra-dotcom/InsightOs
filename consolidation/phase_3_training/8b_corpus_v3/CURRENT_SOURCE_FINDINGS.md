# Current-source runtime verification

The previously running insightos-backend mounts a different checkout at Desktop/InsightOs/New folder/InsightOs-acceptance/backend. Its specialist_agents.py SHA-256 was b41f568a835b1dea7eeeb8a4bafe5844e465552e9fb75404e783c2eff261038b. The workspace file was 722b1693bdd8ea9b5a27c07e31378a49a04995e8b118cfb99f3e3c4744c9d2da.

This mismatch limits the previous captures as evidence for current production compatibility. Their original acceptance artifacts are preserved. A new provenance-equivalence review is required before training on them.

The current-source backend could read the old synthetic EDA, but authenticated API requests failed because its users model expects dashboard_cooldown_until, absent from the existing database. That database was preserved.

A separate PostgreSQL database insightos_phase33_training was created with current SQLAlchemy metadata, and a current-source API runs on loopback port 8005 in insightos-phase33-postgres-api. Schema creation used metadata.create_all in the empty database. Migration replay has not been verified. The source mount is read-only. Synthetic datasets share the existing object storage service and carry unique checksums and explicit provenance.

trace_current_cooling.json records ten real current-source API events, including a normalization prerequisite failure, successful normalization and EDA, persisted result retrieval and duplicate report submissions reusing one workflow/result identity.

The existing analytics specialist was invoked diagnostically against the previously persisted synthetic EDA through the current specialist function. It returned an invalid finding-ID selection and the production validator raised interpretation_invalid after 18.88 seconds. This result is diagnostic evidence only. It does not establish a successful scheduled handoff.

Temporary SQLite fixture startup was insufficient because uploads require PostgreSQL execution behavior. The final capture uses PostgreSQL. Diagnostic current-source and fixture containers remain available for investigation. Existing model assignments were preserved.

The corpus remains NOT TRAINING READY. Accepted payload counts remain 13/5/6. The new current-source trace is PENDING_REVIEW and has not increased accepted counts. Pending work includes provenance-equivalence review of inherited captures, successful scheduled specialist interpretation, retries/partial states, expanded semantic evaluation, migration replay and Kaggle execution.
