# Security endpoint audit

## Discovery and outcome

The original checkout had public one-time profile creation and no login, password management, credential validation, session handling, middleware identity or frontend route gate. Modern endpoints queried the sole User as an implicit owner. Several older dataset handlers authorized a bare identifier. Conversation listing did not filter by an owner and standalone conversations had no owner column. Workflow retrieval already checked a persisted owner, but the caller did not have authenticated identity.

The table covers 72 operations, including 61 protected application operations and four framework documentation paths. CORS preflight is infrastructure handling. No application admin routes are registered. Paths sharing a resource are listed separately, including reads and writes.

| Method | Path | Resource handler | Access | Current policy and relevant risk |
|---|---|---|---|---|
| POST | `/api/v1/analytics/eda-reports` | `generate_eda_evidence_report` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/analytics/forecasts/monthly` | `create_monthly_forecast` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/analytics/forecasts/monthly/{workflow_id}` | `get_monthly_forecast` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/analytics/ml/suitability` | `assess_ml_suitability` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/analytics/ml/supervised` | `get_latest_supervised_evaluation` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/analytics/ml/supervised` | `create_supervised_evaluation` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/analytics/ml/supervised/{workflow_id}` | `get_supervised_evaluation` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/analytics/multi-dataset/analyze` | `analyze_multiple_datasets` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/analytics/multi-dataset/relationships` | `recommend_multi_dataset_relationships` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/analytics/reports` | `generate_analytics_report` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/auth/login` | `login` | Public session entry | CSRF header; login/register require credentials; logout revokes valid cookie if present |
| POST | `/api/v1/auth/logout` | `logout` | Public session entry | CSRF header; login/register require credentials; logout revokes valid cookie if present |
| POST | `/api/v1/auth/register` | `register` | Public session entry | CSRF header; login/register require credentials; logout revokes valid cookie if present |
| GET | `/api/v1/chat/analytics/capabilities` | `get_chat_analytics_capabilities` | Authenticated | Validated session; no user-owned record selected |
| POST | `/api/v1/chat/analytics/executions` | `execute_analytics_journey` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/chat/analytics/plans` | `execute_analytics_plan` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/chat/conversations` | `list_conversations` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/chat/conversations` | `create_conversation` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/chat/conversations/{conversation_id}` | `get_conversation` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/chat/conversations/{conversation_id}/messages` | `send_conversation_message` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/chat/provider-status` | `get_chat_provider_status` | Authenticated | Validated session; no user-owned record selected |
| GET | `/api/v1/chat/workflows/{workflow_id}` | `get_chat_workflow` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/chat/workflows/{workflow_id}/recover` | `recover_chat_workflow` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/chat/workflows/{workflow_id}/tasks/{task_key}/analytics-result` | `get_chat_analytics_workflow_result` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/dashboards` | `list_dashboards` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/dashboards` | `create_dashboard` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| DELETE | `/api/v1/dashboards/{dashboard_id}` | `delete_dashboard` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/dashboards/{dashboard_id}` | `get_dashboard` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| PUT | `/api/v1/dashboards/{dashboard_id}` | `update_dashboard` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/dashboards/{dashboard_id}/analytics-results` | `save_analytics_result_to_dashboard` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/dashboards/{dashboard_id}/forecasts` | `save_forecast_to_dashboard` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| PATCH | `/api/v1/dashboards/{dashboard_id}/presentation` | `update_dashboard_presentation` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| DELETE | `/api/v1/datasets/{dataset_id}` | `delete_dataset` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}` | `get_dataset` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/datasets/{dataset_id}/files` | `list_dataset_files` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/datasets/{dataset_id}/files` | `upload_dataset_file` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}` | `get_dataset_file` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/download` | `download_dataset_file` | Owner-authorized | New original attachment endpoint; checks dataset and nested file before MinIO |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/eda` | `list_dataset_file_eda_analyses` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| POST | `/api/v1/datasets/{dataset_id}/files/{file_id}/eda` | `analyze_dataset_file_eda` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/eda/{analysis_id}` | `get_dataset_file_eda_analysis` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/normalization` | `get_dataset_file_normalization` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| POST | `/api/v1/datasets/{dataset_id}/files/{file_id}/normalize` | `normalize_dataset_file` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/preprocess` | `list_dataset_file_preprocess_executions` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| POST | `/api/v1/datasets/{dataset_id}/files/{file_id}/preprocess` | `preprocess_dataset_file` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/preprocess/{execution_id}` | `get_dataset_file_preprocess_execution` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/preprocess/{execution_id}/artifact` | `download_preprocessed_artifact` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/profile` | `get_dataset_file_profile` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/quality-analysis` | `get_dataset_file_quality_analysis` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| POST | `/api/v1/datasets/{dataset_id}/files/{file_id}/quality-analysis` | `analyze_dataset_file_quality` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}/files/{file_id}/quality-rule-plan` | `get_dataset_file_quality_rule_plan` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}/schema-analyses` | `list_dataset_schema_analyses` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| POST | `/api/v1/datasets/{dataset_id}/schema-analyses` | `analyze_dataset_schema` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/datasets/{dataset_id}/schema-analyses/{analysis_id}` | `get_dataset_schema_analysis` | Owner-authorized | Legacy direct-ID route now checks dataset parent before resource access |
| GET | `/api/v1/preprocessing/operations` | `list_preprocessing_operations` | Authenticated | Validated session; no user-owned record selected |
| GET | `/api/v1/projects` | `list_projects` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/projects` | `create_project` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/projects/{project_id}` | `get_project` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/projects/{project_id}/datasets` | `list_project_datasets` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| POST | `/api/v1/projects/{project_id}/datasets` | `create_dataset` | Owner-authorized | Validates session and resource owner or writes new state under that owner |
| GET | `/api/v1/quality-rules` | `list_quality_rules` | Authenticated | Validated session; no user-owned record selected |
| GET | `/api/v1/quality-rules/{rule_id}` | `get_quality_rule` | Authenticated | Validated session; no user-owned record selected |
| GET | `/api/v1/system/info` | `system_info` | Authenticated | Validated session; no user-owned record selected |
| GET | `/api/v1/workspace/profile` | `get_local_workspace_profile` | Authenticated | Returns only the credential principal; public local-profile creation removed |
| GET | `/docs` | `FastAPI documentation` | System documentation | Public framework metadata; restrict at shared ingress if internal |
| GET | `/docs/oauth2-redirect` | `FastAPI documentation` | System documentation | Public framework metadata; restrict at shared ingress if internal |
| GET | `/health` | `health_check` | System probe | Public probe; keep dependency probes internal at ingress |
| GET | `/health/database` | `database_health_check` | System probe | Public probe; keep dependency probes internal at ingress |
| GET | `/health/redis` | `redis_health_check` | System probe | Public probe; keep dependency probes internal at ingress |
| GET | `/health/storage` | `storage_health_check` | System probe | Public probe; keep dependency probes internal at ingress |
| GET | `/openapi.json` | `FastAPI documentation` | System documentation | Public framework metadata; restrict at shared ingress if internal |
| GET | `/redoc` | `FastAPI documentation` | System documentation | Public framework metadata; restrict at shared ingress if internal |

No API accepts a storage key or LangGraph thread ID as an authorization credential. There are no independent file replacement, arbitrary artifact fetch, notification, standalone report-ID, or checkpoint-read endpoints. Dashboard exports use the existing client display and saved owner-scoped definitions. The original file download added here serves a single authorized file as an attachment. Legacy POST /api/v1/workspace/profile was replaced by the authentication entry points.

Unauthorized access returns 401 at the session boundary, 403 for a missing mutation verification header with a valid session, or 404 for foreign resources. Request-shape validation can return 422. Authentication request validation omits input values.
