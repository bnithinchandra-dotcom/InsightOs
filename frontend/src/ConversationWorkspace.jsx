import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import {
  cleanedDatasetDownloadUrl,
  createDashboard,
  createConversation,
  createDataset,
  createProject,
  executeAnalyticsJourney,
  executeAnalyticsPlan,
  getAnalyticsCapabilities,
  getDashboards,
  getChatProviderStatus,
  getChatRequestStatus,
  getConversation,
  getCleaningComparison,
  getProjectDatasets,
  getProjects,
  normalizeDatasetFile,
  saveAnalyticsResultToDashboard,
  sendConversationMessage,
  uploadDatasetFile,
} from './api'
import { ChartCard } from './Dashboards'
import ConversationComposer from './ConversationComposer'
import DataExplorer from './DataExplorer'
import VisualizationCanvas from './VisualizationCanvas'

const MESSAGE_PAGE_SIZE = 25

const MODEL_ROLES = [
  { key: 'orchestrator', label: 'Tool selection' },
  { key: 'data_intelligence', label: 'Data intelligence' },
  { key: 'analytics_modelling', label: 'Analytics' },
  { key: 'insights_visualization', label: 'Visualization' },
]

const GENERAL_EXAMPLE_GOALS = [
  'What is data, in simple terms?',
  'What is a business and how does it create value?',
  'How do businesses make money?',
  'What is the difference between revenue and profit?',
]

const DATASET_EXAMPLE_GOALS = [
  'What patterns or outliers stand out?',
  'Which columns are most useful for understanding performance?',
  'What questions can I answer using this data?',
]

const REPORT_TOOLS = new Set([
  'generate_evidence_report',
  'generate_eda_evidence_report',
])

const INTERNAL_CHAT_RESULTS = new Set([
  'orchestration_trace',
  'orchestrator_contract_repair',
  'specialist_handoff',
  'claim_validator',
  'list_projects',
  'list_datasets',
  'list_files',
])

const UNSUPPORTED_CHAT_MESSAGE = 'I couldn’t complete that analysis in chat. Try asking for a dataset summary or a data quality check.'

export function assistantMessageText(message, results) {
  const { execution_status: status, error_code: errorCode } = message.metadata ?? {}
  const trace = results.find((result) => result.tool === 'orchestration_trace')
  if (results.some((result) => result.type === 'pending_clarification'
    && Array.isArray(result.questions)
    && result.questions.some((question) => typeof question === 'string' && question.trim()))) {
    return 'I need one more detail before I can continue.'
  }
  if (status === 'unsupported' || errorCode === 'unsupported_capability'
    || trace?.data?.outcome === 'unsupported'
    || message.content?.startsWith('This chat path cannot compute')) {
    return UNSUPPORTED_CHAT_MESSAGE
  }
  if (errorCode === 'provider_timeout') {
    if (results.some((result) => result.error_code === 'invalid_join_order'
      || result.summary === 'Join steps must add sources in the selected order.')) {
      return 'I couldn’t build the report because the tables could not be joined. Specify the starting table and the matching columns, then try again.'
    }
    return 'The AI assistant took too long to respond. Try again or ask a smaller question.'
  }
  if (errorCode === 'provider_queue_timeout') {
    return 'The AI model was busy. Wait for the other request to finish, then try again.'
  }
  if (errorCode === 'workflow_deadline_exceeded') {
    return 'This request reached its time limit. Start a new request to try again.'
  }
  if (['specialist_handoff_not_dispatched', 'specialist_handoff_unavailable'].includes(errorCode)) {
    return 'I couldn’t start that analysis. Try a narrower request with the metric and columns you want to use.'
  }
  if (status === 'failed' || status === 'provider_unavailable') {
    if (['account_model_cooldown', 'preprocessing_input_limit', 'summary_file_required',
      'summary_source_unavailable', 'dataset_source_required', 'dataset_source_unavailable',
      'dataset_measurement_unavailable'].includes(errorCode) && message.content?.trim()) {
      return message.content
    }
    if (errorCode === 'provider_not_configured') return 'Connect an AI model to use the assistant.'
    return 'I couldn’t complete this request. Please try again.'
  }
  return message.content?.trim() ? message.content : 'No response was generated. Please try again.'
}

export function toVisualizationArtifact(id, tool, data, summary, references = [], warnings = [], objective = '') {
  const charts = Array.isArray(data?.charts) ? data.charts : []
  const findings = Array.isArray(data?.findings) ? data.findings : []
  if (tool === 'run_eda_analysis' && data?.result?.status === 'completed') {
    const { result } = data
    const columns = Array.isArray(result.columns) ? result.columns : []
    const p90Only = /\b(?:p\s*90|90th percentile)\b/i.test(objective)
      && /\b(?:do not|don't|avoid|without|omit|exclude)\s+(?:report\s+)?(?:the\s+)?(?:mean|average)\b/i.test(objective)
    const metrics = columns.flatMap(({ name, statistics }) => (p90Only
      ? [['P90', statistics?.percentiles_linear?.['90.0']]]
      : [['Minimum', statistics?.minimum], ['Maximum', statistics?.maximum], ['Mean', statistics?.mean]]
    ).filter(([, value]) => Number.isFinite(value)).map(([label, value]) => ({
      label: `${name} · ${label}`, value,
    })))
    const distributions = columns.flatMap(({ name, statistics }) => {
      const histogram = statistics?.histogram
      let labels
      let values
      if (Array.isArray(histogram?.counts) && histogram.counts.length
        && Array.isArray(histogram.edges) && histogram.edges.length === histogram.counts.length + 1
        && histogram.counts.every(Number.isFinite) && histogram.edges.every(Number.isFinite)) {
        labels = histogram.counts.map((_, index) => `${histogram.edges[index]}–${histogram.edges[index + 1]}`)
        values = histogram.counts
      } else if (Array.isArray(statistics?.frequencies) && statistics.frequencies.length
        && statistics.frequencies.every((item) => typeof item?.value === 'string' && Number.isFinite(item.count))) {
        labels = statistics.frequencies.map(({ value }) => value)
        values = statistics.frequencies.map(({ count }) => count)
      } else return []
      return [{
        chart_type: 'bar',
        title: `${name} distribution`,
        x_field: name,
        y_field: 'Frequency',
        data: {
          labels,
          series: [{ name: 'Frequency', values }],
        },
      }]
    })
    if (Number.isFinite(result.rows_analyzed)) metrics.unshift({ label: 'Rows analyzed', value: result.rows_analyzed })
    return {
      id, kind: 'EDA', title: 'Exploratory data analysis', summary, metrics,
      charts: [...charts, ...distributions], findings, warnings, reference: null,
    }
  }
  if (!charts.length && !(REPORT_TOOLS.has(tool) && findings.length)) return null

  const reference = references.find((item) => (
    item.type === 'analytics_workflow_result'
    && typeof item.workflow_id === 'string'
    && typeof item.task_id === 'string'
  ))
  return {
    id,
    kind: tool.replaceAll('_', ' '),
    title: typeof summary === 'string' && summary.trim()
      ? summary
      : tool.replaceAll('_', ' '),
    summary: typeof data?.summary === 'string' ? data.summary : '',
    metrics: Array.isArray(data?.metrics) ? data.metrics : [],
    layout: Array.isArray(data?.layout) ? data.layout : [],
    dashboardId: tool === 'automatic_dashboard' ? data?.dashboard_id : null,
    dashboardRevision: tool === 'automatic_dashboard' ? data?.dashboard_revision : null,
    charts,
    findings,
    warnings: Array.isArray(warnings) ? warnings : [],
    reference,
  }
}

function structuredResults(message) {
  const results = message.metadata?.structured_results
  return Array.isArray(results)
    ? results.filter((result) => result && typeof result === 'object' && !Array.isArray(result))
    : []
}

function artifactsFromMessages(items) {
  let objective = ''
  return mergeArtifacts([], items.flatMap((message) => {
    if (message.role === 'user') {
      objective = message.content ?? ''
      return []
    }
    if (message.role !== 'assistant') return []
    return structuredResults(message).flatMap((result, index) => {
      if (INTERNAL_CHAT_RESULTS.has(result.tool) || result.type === 'pending_clarification'
        || result.status === 'failed' || result.status === 'blocked') return []
      const dashboardId = result.tool === 'automatic_dashboard' ? result.data?.dashboard_id : null
      if (result.tool === 'automatic_dashboard'
        && (result.status !== 'succeeded' || typeof dashboardId !== 'string' || !dashboardId.trim())) return []
      const artifact = toVisualizationArtifact(
        dashboardId ? `dashboard-${dashboardId}` : `message-${message.id}-${index}`,
        typeof result.tool === 'string' && result.tool ? result.tool : 'assistant result',
        result.data,
        result.summary,
        result.references,
        result.warnings,
        objective,
      )
      return artifact ? [artifact] : []
    })
  }))
}

function mergeArtifacts(current, incoming) {
  if (!incoming.length) return current
  const merged = new Map(current.map((artifact) => [artifact.id, artifact]))
  incoming.forEach((artifact) => {
    const previous = merged.get(artifact.id)
    if (previous?.dashboardRevision > artifact.dashboardRevision) return
    merged.set(artifact.id, artifact)
  })
  return [...merged.values()]
}

function validateAnalyticsPlanDraft(plan, capabilities, limits) {
  if (!plan || typeof plan !== 'object' || Array.isArray(plan)) {
    return 'An analytics plan must be a JSON object.'
  }
  if (!Array.isArray(plan.operations)) {
    return 'The analytics plan must contain an operations array.'
  }
  const maximumOperations = limits?.maximum_operations ?? 5
  const maximumDepth = limits?.maximum_dependency_depth ?? 4
  if (plan.operations.length < 1 || plan.operations.length > maximumOperations) {
    return `A plan must contain 1 to ${maximumOperations} operations.`
  }
  const ids = plan.operations.map((operation) => operation?.operation_id)
  if (ids.some((id) => typeof id !== 'string' || !/^[A-Za-z][A-Za-z0-9_-]{0,47}$/.test(id))) {
    return 'Each operation needs a valid operation_id.'
  }
  if (new Set(ids).size !== ids.length) {
    return 'Operation IDs must be unique.'
  }
  const known = new Set(ids)
  const eligible = new Set(
    capabilities
      .filter((capability) => capability.plan_eligible)
      .map((capability) => capability.operation),
  )
  for (const operation of plan.operations) {
    if (!eligible.has(operation.operation)) {
      return `Operation "${operation.operation}" is not eligible for analytics plans.`
    }
    if (!operation.parameters || typeof operation.parameters !== 'object' || Array.isArray(operation.parameters)) {
      return `Operation "${operation.operation_id}" parameters must be a JSON object.`
    }
    const dependencies = operation.depends_on ?? []
    if (!Array.isArray(dependencies) || new Set(dependencies).size !== dependencies.length) {
      return `Operation "${operation.operation_id}" has invalid dependencies.`
    }
    if (dependencies.includes(operation.operation_id)) {
      return `Operation "${operation.operation_id}" cannot depend on itself.`
    }
    if (dependencies.some((dependency) => !known.has(dependency))) {
      return `Operation "${operation.operation_id}" depends on an unknown operation.`
    }
    if ((operation.result_references ?? []).length > 0) {
      return 'Registered report operations do not support upstream result handoffs.'
    }
  }
  const pending = new Set(ids)
  const ordered = []
  const depths = new Map()
  while (pending.size) {
    const ready = plan.operations.filter((operation) => (
      pending.has(operation.operation_id)
      && (operation.depends_on ?? []).every((dependency) => ordered.includes(dependency))
    ))
    if (!ready.length) return 'Operation dependencies must not contain a cycle.'
    for (const operation of ready) {
      const depth = 1 + Math.max(
        0,
        ...(operation.depends_on ?? []).map((dependency) => depths.get(dependency)),
      )
      if (depth > maximumDepth) {
        return `Dependency depth cannot exceed ${maximumDepth} operations.`
      }
      depths.set(operation.operation_id, depth)
    }
    ready.forEach((operation) => {
      ordered.push(operation.operation_id)
      pending.delete(operation.operation_id)
    })
  }
  return ''
}

function ProviderBadge({ status, message }) {
  if (!status) return null
  const label = status.status.replaceAll('_', ' ')
  const cls = `provider-badge provider-${status.status}`
  return (
    <span className={cls} title={message ?? label}>
      <span className="provider-dot" />
      Model: {label}
    </span>
  )
}

function ToolActivityTimeline({ activities }) {
  if (!activities?.length) return null
  return (
    <div className="tool-timeline" aria-label="Agent steps">
      {activities.map((activity, index) => (
        <div className={`tool-activity tool-step tool-${activity.status}`} key={`${activity.tool_name}-${index}`}>
          <span className="tool-step-dot" aria-hidden="true" />
          <div className="tool-step-body">
            <strong>{activity.label}</strong>
            {activity.summary && <span>{activity.summary}</span>}
          </div>
        </div>
      ))}
    </div>
  )
}

function ModelRoles({ models, modelStatuses }) {
  const roles = MODEL_ROLES.filter(({ key }) => models?.[key])
  if (!roles.length) return null

  return (
    <dl className="assistant-model-roles" aria-label="Configured model roles">
      {roles.map(({ key, label }) => {
        const modelStatus = modelStatuses?.[key]
        return (
          <div className="assistant-model-role" key={key}>
            <dt>{label}</dt>
            <dd>
              {models?.[key] && <span className="assistant-model-name">{models[key]}</span>}
              {modelStatus?.validation_status && (
                <span className={`assistant-model-status tool-${modelStatus.validation_status}`}>
                  {modelStatus.validation_status === 'candidate' ? 'candidate · validation pending' : modelStatus.validation_status}
                </span>
              )}
              {modelStatus?.availability === 'missing' && (
                <span className="assistant-model-status tool-failed">not installed</span>
              )}
            </dd>
          </div>
        )
      })}
    </dl>
  )
}

export function CleaningArtifactCard({ artifact }) {
  const [comparison, setComparison] = useState(null)
  const [comparisonError, setComparisonError] = useState('')
  const [loading, setLoading] = useState(false)

  const loadComparison = async () => {
    if (!artifact?.execution_id) return
    setLoading(true)
    setComparisonError('')
    try {
      const result = await getCleaningComparison(
        artifact.dataset_id,
        artifact.file_id,
        artifact.execution_id,
      )
      setComparison(result)
    } catch (error) {
      setComparisonError(error?.message || 'Comparison could not be loaded.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="structured-chat-result result-card">
      <p className="result-card-summary">
        <strong>{artifact.table_name}</strong> · {artifact.rows?.toLocaleString()} rows
      </p>
      <p>Saved as file {artifact.cleaned_file_id} in this dataset.</p>
      <div className="dashboard-actions">
        {artifact.csv_available && (
          <a className="button button-primary" href={cleanedDatasetDownloadUrl(artifact, 'csv')}>
            Download cleaned CSV
          </a>
        )}
        <a className="button button-secondary" href={cleanedDatasetDownloadUrl(artifact, 'parquet')}>
          Download cleaned Parquet
        </a>
        <button className="button button-secondary" type="button" onClick={loadComparison} disabled={loading}>
          {loading ? 'Loading comparison...' : 'Compare with original'}
        </button>
      </div>
      {comparisonError && <p className="result-card-error">{comparisonError}</p>}
      {comparison && (
        <div className="cleaning-comparison">
          <p><strong>Original vs cleaned</strong></p>
          <p>
            Rows: {comparison.original.row_count.toLocaleString()} → {comparison.cleaned.row_count.toLocaleString()} ·
            {' '}Columns: {comparison.original.column_count} → {comparison.cleaned.column_count}
          </p>
          <p>
            Duplicate rows: {comparison.original.duplicate_row_count.toLocaleString()} → {comparison.cleaned.duplicate_row_count.toLocaleString()}
          </p>
          <p>
            Missing values:
            {' '}
            {Object.entries(comparison.differences.missing_value_changes ?? {}).map(([column, change]) =>
              `${column}: ${change.before ?? 'unavailable'} → ${change.after ?? 'unavailable'}`
            ).join('; ') || 'none'}
          </p>
          <p>
            Numeric summaries:
            {' '}
            {Object.entries(comparison.original.numeric ?? {}).length === 0
              ? 'none available'
              : Object.entries(comparison.original.numeric).map(([column, before]) => {
                  const after = comparison.cleaned.numeric?.[column]
                  if (before.status !== 'available' || after?.status !== 'available') {
                    return `${column}: unavailable`
                  }
                  return `${column}: min ${before.min} → ${after.min}, max ${before.max} → ${after.max}, mean ${before.mean} → ${after.mean}, median ${before.median} → ${after.median}`
                }).join('; ')}
          </p>
          {(comparison.differences.columns_removed.length > 0 || comparison.differences.columns_added.length > 0) && (
            <p>
              Removed: {(comparison.differences.columns_removed ?? []).join(', ') || 'none'} ·
              {' '}Added: {(comparison.differences.columns_added ?? []).join(', ') || 'none'}
            </p>
          )}
          {(comparison.differences.type_changes ?? []).length > 0 && (
            <p>Type changes: {comparison.differences.type_changes.map((item) => `${item.column}: ${item.before} → ${item.after}`).join('; ')}</p>
          )}
          <p>Operations: {(comparison.operations ?? []).map((step) => step.operation_id).join(', ') || 'none'}</p>
        </div>
      )}
    </div>
  )
}

export function StructuredResultCard({ result, onSave, onConfirmCleaning, showCharts = true }) {
  const [submittedCleaningPlan, setSubmittedCleaningPlan] = useState(null)
  if (result.tool === 'dataset_measurements' && result.status === 'succeeded') {
    const source = result.data
    return (
      <details className="structured-chat-result result-card">
        <summary>Verified source</summary>
        <p>Dataset {source.dataset_id} · File {source.file_id} · Table {source.table_index + 1}</p>
        <p>Normalized artifact <code>{source.normalized_artifact_sha256}</code></p>
      </details>
    )
  }
  if (result.tool === 'automatic_dashboard' && result.data?.dashboard_id) {
    return <a className="button button-secondary" href={`#dashboards?dashboardId=${encodeURIComponent(result.data.dashboard_id)}`}>Open saved dashboard</a>
  }
  if (result.type === 'pending_clarification') {
    const questions = Array.isArray(result.questions)
      ? result.questions.filter((question) => typeof question === 'string' && question.trim())
      : []
    if (!questions.length) return null
    return (
      <div className="structured-chat-result result-card">
        <p className="result-card-summary"><strong>Clarification needed</strong></p>
        <ul>
          {questions.map((question, index) => <li key={index}>{question}</li>)}
        </ul>
      </div>
    )
  }
  if (result.tool === 'cleaning_plan' && result.status === 'succeeded') {
    const plan = result.data
    const submitted = submittedCleaningPlan === String(plan.id) || plan.confirmationSubmitted
    return (
      <div className="structured-chat-result result-card">
        <p className="result-card-summary"><strong>Cleaning plan preview</strong></p>
        <p>
          {plan.preview?.rows_before?.toLocaleString()} rows and {plan.preview?.columns_before} columns before;
          {' '}{plan.preview?.rows_after?.toLocaleString()} rows and {plan.preview?.columns_after} columns after.
          {' '}The original file remains unchanged.
        </p>
        <ul>
          {(plan.preview?.expected_behavior ?? []).map((step, index) => {
            const summary = step.summary ?? {}
            const effects = [
              Number.isInteger(summary.rows_removed) && `${summary.rows_removed} rows removed`,
              Number.isInteger(summary.values_changed) && `${summary.values_changed} values changed`,
              Number.isInteger(summary.outliers_detected) && `${summary.outliers_detected} outliers detected`,
            ].filter(Boolean)
            return (
              <li key={index}>
                {step.operation_id} on {(step.columns ?? []).join(', ')}
                {effects.length > 0 && ` — ${effects.join('; ')}`}
              </li>
            )
          })}
        </ul>
        <p>Plan expires at {plan.expires_at}.</p>
        {plan.status === 'Requested' && !plan.approvalSuperseded && (
          <button className="button button-primary" type="button" disabled={submitted}
            onClick={async () => {
              if (submitted) return
              setSubmittedCleaningPlan(String(plan.id))
              if (await onConfirmCleaning(plan) === false) setSubmittedCleaningPlan('')
            }}>
            {submitted ? 'Confirmation submitted' : 'Confirm and create cleaned file'}
          </button>
        )}
      </div>
    )
  }
  if (result.tool === 'cleaning_history' && result.status === 'succeeded') {
    return (
      <div className="structured-chat-result result-card">
        <p className="result-card-summary"><strong>Cleaned files</strong></p>
        <ul>
          {(result.data?.items ?? []).map((item) => (
            <li key={item.execution_id}>
              File {item.cleaned_file_id} from file {item.source_file_id} · {item.rows_after?.toLocaleString()} rows · {(item.operations ?? []).join(', ')}
            </li>
          ))}
        </ul>
      </div>
    )
  }
  if (result.tool === 'clean_dataset' && result.status === 'succeeded') {
    const artifact = result.data
    return <CleaningArtifactCard artifact={artifact} />
  }
  const isReport = ['generate_evidence_report', 'generate_eda_evidence_report'].includes(result.tool)
  const resultLabel = isReport ? 'Analysis report' : 'Assistant result'
  const saveRefs = isReport && result.status === 'succeeded'
    ? (result.references ?? []).filter(
        (reference) =>
          reference.type === 'analytics_workflow_result'
          && typeof reference.workflow_id === 'string'
          && typeof reference.task_id === 'string',
      )
    : []

  return (
    <details className="structured-chat-result result-card" open>
      <summary>{resultLabel}</summary>
      {result.summary && <p className="result-card-summary">{result.summary}</p>}
      {showCharts && result.data?.charts?.map((chart) => (
        <ChartCard chart={chart} key={`${chart.title}-${chart.x_field}-${chart.y_field}`} />
      ))}
      {showCharts && result.data?.findings?.slice(0, 10).map((finding) => (
        <p className="result-finding" key={finding.id ?? finding.statement}>{finding.statement}</p>
      ))}
      {saveRefs.map((reference) => (
        <button
          className="button button-secondary result-save-btn"
          type="button"
          key={`${reference.workflow_id}-${reference.task_id}`}
          onClick={() => onSave(reference)}
        >
          Save verified report to dashboard
        </button>
      ))}
    </details>
  )
}

function storedChatSubmission(conversationId) {
  try {
    const submission = JSON.parse(sessionStorage.getItem(`insightos-chat-submission:${conversationId}`))
    if (submission?.conversationId === conversationId && typeof submission.content === 'string'
      && typeof submission.requestId === 'string') return submission
  } catch { /* Storage may be unavailable. */ }
  return null
}

function ConversationWorkspace({
  selectedConversationId = null,
  onNewConversation,
  newConversationRequest = 0,
  onHistoryChanged,
  active = true,
  datasetContext,
  onConversationCreated,
  onConversationRestored,
}) {
  const [conversation, setConversation] = useState(null)
  const [messages, setMessages] = useState([])
  const latestAssistantMessageId = messages.findLast((message) => message.role === 'assistant')?.id
  const [pendingPrompt, setPendingPrompt] = useState('')
  const [showJumpToLatest, setShowJumpToLatest] = useState(false)
  const [workspaceMode, setWorkspaceMode] = useState('conversation')
  const [workspaceArtifacts, setWorkspaceArtifacts] = useState([])
  const [activeVisualizationId, setActiveVisualizationId] = useState('')
  const [dataExplorerOpen, setDataExplorerOpen] = useState(true)
  const [assistantOpen, setAssistantOpen] = useState(true)
  const [selectedTable, setSelectedTable] = useState(null)
  const [mobilePanel, setMobilePanel] = useState('assistant')
  const [hasOlderMessages, setHasOlderMessages] = useState(false)
  const [projects, setProjects] = useState([])
  const [datasets, setDatasets] = useState([])
  const [projectId, setProjectId] = useState(datasetContext?.projectId ?? '')
  const [datasetId, setDatasetId] = useState(datasetContext?.datasetId ?? '')
  const [providerStatus, setProviderStatus] = useState(null)
  const [draft, setDraft] = useState('')
  const [retrySubmission, setRetrySubmission] = useState(null)
  const [revisionTarget, setRevisionTarget] = useState(null)
  const [pendingSource, setPendingSource] = useState(null)
  const [loading, setLoading] = useState(true)
  const [sendingPhase, setSendingPhase] = useState('')
  const sending = Boolean(sendingPhase)
  const [longModelWait, setLongModelWait] = useState(false)
  const [error, setError] = useState('')
  const restoringDatasetConversation = Boolean(datasetContext && selectedConversationId && !conversation && !error)
  const [dashboardOptions, setDashboardOptions] = useState([])
  const [analyticsSaveTarget, setAnalyticsSaveTarget] = useState('')
  const [newDashboardTitle, setNewDashboardTitle] = useState('')
  const [pendingAnalyticsSave, setPendingAnalyticsSave] = useState(null)
  const [savingAnalytics, setSavingAnalytics] = useState(false)
  const [saveNotice, setSaveNotice] = useState('')
  const [analyticsCapabilities, setAnalyticsCapabilities] = useState([])
  const [analyticsOperation, setAnalyticsOperation] = useState('')
  const [analyticsParameters, setAnalyticsParameters] = useState('{}')
  const [analyticsExecution, setAnalyticsExecution] = useState(null)
  const [runningAnalytics, setRunningAnalytics] = useState(false)
  const [analyticsPlanDraft, setAnalyticsPlanDraft] = useState('{"operations":[]}')
  const [analyticsPlanExecution, setAnalyticsPlanExecution] = useState(null)
  const [runningAnalyticsPlan, setRunningAnalyticsPlan] = useState(false)
  const [analyticsPlanLimits, setAnalyticsPlanLimits] = useState(null)
  const [capabilityError, setCapabilityError] = useState('')
  const messageViewportRef = useRef(null)
  const messageThreadRef = useRef(null)
  const followLatest = useRef(true)
  const prependScroll = useRef(null)
  const composerInputRef = useRef(null)
  const requestedConversationId = useRef(null)
  const conversationRequestToken = useRef(0)
  const submissionInFlight = useRef(false)
  const pendingSubmission = useRef(null)
  const handledNewConversationRequest = useRef(newConversationRequest)
  const cleaningConfirmations = useRef(new Set())
  const [submittedCleaningPlans, setSubmittedCleaningPlans] = useState(() => new Set())
  const isEmbeddedDatasetChat = Boolean(datasetContext)

  useEffect(() => {
    if (!active) return undefined
    const controller = new AbortController()
    const loadProvider = getChatProviderStatus(controller.signal)
      .then((status) => setProviderStatus(status))
    const loadProjects = isEmbeddedDatasetChat
      ? Promise.resolve()
      : getProjects(controller.signal).then((projectItems) => setProjects(projectItems))
    Promise.all([loadProvider, loadProjects])
      .then(() => {})
      .catch((requestError) => {
        if (requestError.name !== 'AbortError') setError(requestError.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [active, isEmbeddedDatasetChat])

  useEffect(() => {
    if (!active) return undefined
    const controller = new AbortController()
    getAnalyticsCapabilities(controller.signal)
      .then((response) => {
        const operations = Array.isArray(response.operations) ? response.operations : []
        setAnalyticsCapabilities(operations)
        setAnalyticsPlanLimits(response.plan_limits ?? null)
        const defaultOperation = operations.find((item) => item.workflow_report_result)
        if (defaultOperation) setAnalyticsOperation(defaultOperation.operation)
      })
      .catch((requestError) => {
        if (requestError.name !== 'AbortError') {
          setCapabilityError(requestError.message)
        }
      })
    return () => controller.abort()
  }, [active])

  useEffect(() => {
    if (!active || !projectId || isEmbeddedDatasetChat) return undefined
    const controller = new AbortController()
    getProjectDatasets(projectId, controller.signal)
      .then((items) => setDatasets(items))
      .catch((requestError) => {
        if (requestError.name !== 'AbortError') setError(requestError.message)
      })
    return () => controller.abort()
  }, [active, projectId, isEmbeddedDatasetChat])

  const scrollToLatest = useCallback(() => {
    followLatest.current = true
    setShowJumpToLatest(false)
    const viewport = messageViewportRef.current
    if (viewport) viewport.scrollTop = viewport.scrollHeight
  }, [])

  function updateScrollPosition(event) {
    const { clientHeight, scrollHeight, scrollTop } = event.currentTarget
    followLatest.current = scrollHeight - scrollTop - clientHeight <= 48
    setShowJumpToLatest(!followLatest.current)
  }

  useLayoutEffect(() => {
    const viewport = messageViewportRef.current
    if (!viewport) return
    const previous = prependScroll.current
    prependScroll.current = null
    if (previous) {
      viewport.scrollTop = previous.top + viewport.scrollHeight - previous.height
    } else if (followLatest.current) {
      viewport.scrollTop = viewport.scrollHeight
    }
  }, [messages, pendingPrompt, sendingPhase, workspaceMode, assistantOpen, mobilePanel, active])

  useEffect(() => {
    const viewport = messageViewportRef.current
    const thread = messageThreadRef.current
    if (!viewport || !thread || typeof ResizeObserver === 'undefined') return undefined
    const observer = new ResizeObserver(() => {
      if (followLatest.current) viewport.scrollTop = viewport.scrollHeight
    })
    observer.observe(viewport)
    observer.observe(thread)
    return () => observer.disconnect()
  }, [active])

  const openConversation = useCallback(async (id) => {
    const requestToken = ++conversationRequestToken.current
    setError('')
    try {
      const result = await getConversation(id, { limit: MESSAGE_PAGE_SIZE })
      let page = result
      if (result.total_messages > MESSAGE_PAGE_SIZE) {
        page = await getConversation(id, {
          limit: MESSAGE_PAGE_SIZE,
          offset: result.total_messages - MESSAGE_PAGE_SIZE,
        })
      }
      if (requestToken !== conversationRequestToken.current) return
      if (datasetContext && (String(result.project_id) !== datasetContext.projectId
        || String(result.dataset_id) !== datasetContext.datasetId)) {
        setError('This conversation belongs to a different dataset.')
        return
      }
      scrollToLatest()
      setPendingPrompt('')
      setConversation(result)
      setRetrySubmission(storedChatSubmission(result.id))
      setMessages(page.messages ?? [])
      const artifacts = artifactsFromMessages(page.messages ?? [])
      setWorkspaceArtifacts(artifacts)
      setActiveVisualizationId(artifacts[artifacts.length - 1]?.id ?? '')
      setWorkspaceMode(artifacts.length ? 'visualization' : 'conversation')
      setAssistantOpen(true)
      setSelectedTable(null)
      setMobilePanel(artifacts.length ? 'canvas' : 'assistant')
      setHasOlderMessages((page.offset ?? 0) > 0)
      setProjectId(result.project_id ? String(result.project_id) : '')
      setDatasetId(result.dataset_id ? String(result.dataset_id) : '')
      onConversationRestored?.(result)
      setPendingSource(null)
    } catch (requestError) {
      if (requestToken === conversationRequestToken.current) setError(requestError.message)
    }
  }, [datasetContext, onConversationRestored, scrollToLatest])

  useEffect(() => {
    if (
      active
      &&
      selectedConversationId
      && String(requestedConversationId.current) !== String(selectedConversationId)
    ) {
      requestedConversationId.current = selectedConversationId
      openConversation(selectedConversationId)
    }
  }, [active, openConversation, selectedConversationId])

  async function startConversation() {
    setError('')
    try {
      const payload = {}
      if (projectId) payload.project_id = Number(projectId)
      if (datasetId) payload.dataset_id = Number(datasetId)
      if (datasetContext?.fileId) payload.file_id = Number(datasetContext.fileId)
      const created = await createConversation(payload)
      setConversation(created)
      if (datasetContext) requestedConversationId.current = created.id
      onConversationCreated?.(created)
      setMessages([])
      setHasOlderMessages(false)
      return created
    } catch (requestError) {
      setError(requestError.message)
      return null
    }
  }

  const startNewConversation = useCallback(() => {
    conversationRequestToken.current += 1
    requestedConversationId.current = null
    setConversation(null)
    setMessages([])
    scrollToLatest()
    setPendingPrompt('')
    setWorkspaceMode('conversation')
    setAssistantOpen(true)
    setWorkspaceArtifacts([])
    setActiveVisualizationId('')
    setSelectedTable(null)
    setMobilePanel('assistant')
    setHasOlderMessages(false)
    setProjectId('')
    setDatasetId('')
    setDraft('')
    setPendingSource(null)
    setError('')
    setSaveNotice('')
    setPendingAnalyticsSave(null)
    onNewConversation?.()
  }, [onNewConversation, scrollToLatest])

  useEffect(() => {
    if (handledNewConversationRequest.current === newConversationRequest) return
    handledNewConversationRequest.current = newConversationRequest
    startNewConversation()
  }, [newConversationRequest, startNewConversation])

  useEffect(() => {
    if (sendingPhase !== 'Waiting for a complete, validated response') {
      setLongModelWait(false)
      return undefined
    }
    const timeout = window.setTimeout(() => setLongModelWait(true), 15000)
    return () => window.clearTimeout(timeout)
  }, [sendingPhase])

  async function loadOlderMessages() {
    if (!conversation || messages.length === 0) return
    const offset = Math.max(0, messages[0].sequence - 1 - MESSAGE_PAGE_SIZE)
    if (offset === messages[0].sequence - 1) return
    const requestToken = conversationRequestToken.current
    try {
      const page = await getConversation(conversation.id, {
        limit: MESSAGE_PAGE_SIZE,
        offset,
      })
      if (requestToken !== conversationRequestToken.current) return
      const viewport = messageViewportRef.current
      if (viewport) prependScroll.current = { top: viewport.scrollTop, height: viewport.scrollHeight }
      const olderArtifacts = artifactsFromMessages(page.messages ?? [])
      setWorkspaceArtifacts((current) => mergeArtifacts(current, olderArtifacts))
      if (!workspaceArtifacts.length && olderArtifacts.length) {
        setActiveVisualizationId(olderArtifacts[olderArtifacts.length - 1].id)
        setWorkspaceMode('visualization')
      }
      setMessages((current) => [...page.messages, ...current])
      setHasOlderMessages(offset > 0)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function submitMessage(event, overrideContent, { confirmCleaning = false, retry = null } = {}) {
    event?.preventDefault()
    const content = (overrideContent ?? draft).trim()
    if (!content || sending || restoringDatasetConversation || submissionInFlight.current) return
    if (retry && retry.conversationId !== conversation?.id) return
    if (datasetContext?.sourceBlocked && !confirmCleaning && !retry) return
    submissionInFlight.current = true
    const requestToken = conversationRequestToken.current
    const progress = new AbortController()

    scrollToLatest()
    setPendingPrompt(content)
    setSendingPhase(pendingSource ? 'Preparing your data' : 'Preparing your request')
    setError('')
    try {
      let activeConversation = conversation
      let priorMessages = messages
      if (pendingSource) {
        let source = pendingSource
        if (!source.projectId) {
          const project = projects.find((item) => String(item.id) === projectId)
            ?? projects.find((item) => item.name === 'Chat uploads')
            ?? await createProject({ name: 'Chat uploads' })
          setProjects((current) => current.some((item) => item.id === project.id) ? current : [...current, project])
          source = { ...source, projectId: project.id }
          setPendingSource(source)
        }
        if (!source.datasetId) {
          const uploadedDataset = await createDataset(source.projectId, { name: source.file.name.slice(0, 255) })
          source = { ...source, datasetId: uploadedDataset.id }
          setPendingSource(source)
        }
        if (!source.fileId) {
          setSendingPhase('Uploading file')
          const { file } = await uploadDatasetFile(source.datasetId, source.file)
          if (file?.status !== 'Ready') throw new Error(file?.error_message || 'The data file is not ready. Check it in My Data.')
          source = { ...source, fileId: file.id }
          setPendingSource(source)
        }
        if (!source.normalized) {
          setSendingPhase('Preparing file for analysis')
          const result = await normalizeDatasetFile(source.datasetId, source.fileId)
          if (result.status !== 'Ready') throw new Error(result.error?.message || 'The file could not be prepared for analysis.')
          source = { ...source, normalized: true }
          setPendingSource(source)
        }
        activeConversation = await createConversation({
          project_id: source.projectId,
          dataset_id: source.datasetId,
          file_id: source.fileId,
        })
        setConversation(activeConversation)
        setProjectId(String(source.projectId))
        setDatasetId(String(source.datasetId))
        setPendingSource(null)
        setMessages([])
        setWorkspaceArtifacts([])
        setActiveVisualizationId('')
        setSelectedTable(null)
        setWorkspaceMode('conversation')
        setMobilePanel('assistant')
        setHasOlderMessages(false)
        requestedConversationId.current = null
        onNewConversation?.()
        priorMessages = []
      } else if (!activeConversation
        || String(activeConversation.project_id ?? '') !== projectId
        || String(activeConversation.dataset_id ?? '') !== datasetId) {
        activeConversation = await startConversation()
        if (!activeConversation) return
        if (conversation) {
          priorMessages = []
          setWorkspaceArtifacts([])
          setActiveVisualizationId('')
          setSelectedTable(null)
          setWorkspaceMode('conversation')
          setMobilePanel('assistant')
          requestedConversationId.current = null
          onNewConversation?.()
        }
      }

      setSendingPhase('Waiting for a complete, validated response')
      const selectedDashboard = workspaceArtifacts.find((artifact) => artifact.id === activeVisualizationId)
      const persistedSubmission = storedChatSubmission(activeConversation.id)
      let revision = retry ? retry.revision : persistedSubmission?.content === content ? persistedSubmission.revision : undefined
      if (!retry && revisionTarget === selectedDashboard?.dashboardId
        && activeConversation.id === conversation?.id && selectedDashboard?.dashboardRevision) {
        revision = { dashboard_id: selectedDashboard.dashboardId, expected_revision: selectedDashboard.dashboardRevision }
      }
      const selectedFileId = datasetContext ? datasetContext.fileId : activeConversation.selected_file_id
      const fileId = retry ? retry.fileId : confirmCleaning ? undefined : selectedFileId ?? undefined
      const sourceVersion = retry ? retry.sourceVersion
        : fileId ? (datasetContext?.sourceVersion ?? activeConversation.selected_file_version) : undefined
      const sameSource = (submission) => submission?.fileId === fileId && submission?.sourceVersion === sourceVersion
      const sameRevision = (submission) => JSON.stringify(submission?.revision) === JSON.stringify(revision)
      if (retry) {
        pendingSubmission.current = retry
      } else if (pendingSubmission.current?.conversationId !== activeConversation.id
        || pendingSubmission.current?.content !== content || !sameSource(pendingSubmission.current) || !sameRevision(pendingSubmission.current)) {
        pendingSubmission.current = {
          conversationId: activeConversation.id,
          content,
          revision,
          fileId,
          sourceVersion,
          requestId: persistedSubmission?.content === content && sameSource(persistedSubmission) && sameRevision(persistedSubmission) && typeof persistedSubmission.requestId === 'string'
            ? persistedSubmission.requestId : crypto.randomUUID(),
        }
      }
      try {
        sessionStorage.setItem(`insightos-chat-submission:${activeConversation.id}`, JSON.stringify(pendingSubmission.current))
      } catch { /* Server admission and its unique workflow identity still apply. */ }
      const { requestId } = pendingSubmission.current
      async function observeProgress() {
        if (progress.signal.aborted) return
        try {
          const status = await getChatRequestStatus(activeConversation.id, requestId, progress.signal)
          if (progress.signal.aborted || requestToken !== conversationRequestToken.current) return
          const phases = {
            admitted: 'Request admitted', running: 'Workflow running',
            dashboard_candidates_ready: 'Dashboard candidates ready',
            dashboard_validated: 'Dashboard validated', dashboard_persisted: 'Dashboard saved',
          }
          if (phases[status.stage]) setSendingPhase(phases[status.stage])
          if (status.stage?.startsWith('dashboard_')) setWorkspaceMode('visualization')
        } catch { /* The admitted response remains authoritative if status is unavailable. */ }
        if (!progress.signal.aborted) setTimeout(observeProgress, 2500)
      }
      setTimeout(observeProgress, 1500)
      const response = await sendConversationMessage(
        activeConversation.id,
        content,
        undefined,
        requestId,
        revision,
        fileId,
        sourceVersion,
      )
      pendingSubmission.current = null
      setRevisionTarget(null)
      try { sessionStorage.removeItem(`insightos-chat-submission:${activeConversation.id}`) } catch { /* Storage may be unavailable. */ }
      if (requestToken !== conversationRequestToken.current) return
      setConversation(response.conversation)
      setRetrySubmission(null)
      onHistoryChanged?.()
      const messagesById = new Map(priorMessages.map((message) => [message.id, message]))
      messagesById.set(response.user_message.id, response.user_message)
      messagesById.set(response.assistant_message.id, response.assistant_message)
      const nextMessages = [...messagesById.values()].sort((a, b) => a.sequence - b.sequence)
      const artifacts = artifactsFromMessages([response.user_message, response.assistant_message])
      setWorkspaceArtifacts((current) => mergeArtifacts(current, artifacts))
      if (artifacts.length) {
        setSelectedTable(null)
        setActiveVisualizationId(artifacts[artifacts.length - 1].id)
        setWorkspaceMode('visualization')
        setMobilePanel('assistant')
      }
      setMessages(nextMessages.slice(-MESSAGE_PAGE_SIZE))
      setHasOlderMessages(
        nextMessages.length > MESSAGE_PAGE_SIZE || nextMessages[0].sequence > 1,
      )
      if (!['provider_timeout', 'provider_queue_timeout'].includes(response.error_code)) setDraft('')
      return true
    } catch (requestError) {
      if (requestToken === conversationRequestToken.current) {
        setError(requestError.message)
        setRetrySubmission(pendingSubmission.current)
      }
    } finally {
      progress.abort()
      submissionInFlight.current = false
      setPendingPrompt('')
      setSendingPhase('')
    }
  }

  async function beginAnalyticsSave(reference) {
    setError('')
    setSaveNotice('')
    try {
      const options = await getDashboards()
      setDashboardOptions(options)
      setAnalyticsSaveTarget(options[0]?.id ?? '__create_dashboard__')
      setNewDashboardTitle('Analytics report')
      setPendingAnalyticsSave(reference)
    } catch (requestError) {
      setError(requestError.message)
    }
  }

  async function saveAnalyticsResult(event) {
    event.preventDefault()
    if (!pendingAnalyticsSave || savingAnalytics) return
    setSavingAnalytics(true)
    setError('')
    setSaveNotice('')
    try {
      let dashboard = dashboardOptions.find(
        (item) => item.id === analyticsSaveTarget,
      )
      if (analyticsSaveTarget === '__create_dashboard__') {
        const title = newDashboardTitle.trim()
        if (!title) return
        dashboard = await createDashboard({
          title,
          description: null,
          analysis_request: null,
          chart_requests: [],
        })
        setDashboardOptions((current) => [dashboard, ...current])
      }
      if (!dashboard) throw new Error('Choose or create a dashboard first.')
      const response = await saveAnalyticsResultToDashboard(dashboard.id, {
        workflow_id: pendingAnalyticsSave.workflow_id,
        task_id: pendingAnalyticsSave.task_id,
      })
      setSaveNotice(
        `Saved the verified analytics result to dashboard "${response.dashboard.title}".`,
      )
      setPendingAnalyticsSave(null)
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setSavingAnalytics(false)
    }
  }

  async function submitStructuredAnalytics(event) {
    event.preventDefault()
    if (!analyticsOperation || runningAnalytics) return
    setRunningAnalytics(true)
    setError('')
    setSaveNotice('')
    setAnalyticsExecution(null)
    setPendingAnalyticsSave(null)
    try {
      let parameters
      try {
        parameters = JSON.parse(analyticsParameters)
      } catch {
        throw new Error('Operation parameters must be valid JSON.')
      }
      if (!parameters || typeof parameters !== 'object' || Array.isArray(parameters)) {
        throw new Error('Operation parameters must be a JSON object.')
      }
      const result = await executeAnalyticsJourney({
        operation: analyticsOperation,
        parameters,
      })
      setAnalyticsExecution(result)
      const artifact = toVisualizationArtifact(
        `workflow-${result.workflow_id}-${result.task_id}`,
        analyticsOperation,
        result.result,
        result.result?.title ?? analyticsOperation,
        result.references,
        result.warnings,
      )
      if (artifact) {
        setWorkspaceArtifacts((current) => mergeArtifacts(current, [artifact]))
        setActiveVisualizationId(artifact.id)
        setWorkspaceMode('visualization')
        setMobilePanel('canvas')
      }
      if (
        result.workflow_status === 'completed'
        && result.task_status === 'completed'
        && typeof result.workflow_id === 'string'
        && typeof result.task_id === 'string'
      ) {
        await beginAnalyticsSave({
          workflow_id: result.workflow_id,
          task_id: result.task_id,
        })
      }
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setRunningAnalytics(false)
    }
  }

  async function submitAnalyticsPlan(event) {
    event.preventDefault()
    if (runningAnalyticsPlan) return
    setError('')
    setSaveNotice('')
    let plan
    try {
      plan = JSON.parse(analyticsPlanDraft)
    } catch {
      setError('Analytics plan must be valid JSON.')
      return
    }
    const validationError = validateAnalyticsPlanDraft(
      plan,
      analyticsCapabilities,
      analyticsPlanLimits,
    )
    if (validationError) {
      setError(validationError)
      return
    }
    setRunningAnalyticsPlan(true)
    try {
      const result = await executeAnalyticsPlan(plan)
      setAnalyticsPlanExecution(result)
      const artifacts = (result.operations ?? []).flatMap((operation) => {
        if (!operation.result) return []
        const artifact = toVisualizationArtifact(
          `plan-${result.plan_id}-${operation.operation_id}`,
          operation.operation,
          operation.result,
          operation.result.title ?? operation.operation.replaceAll('_', ' '),
          operation.result_reference
            ? [{
                type: 'analytics_workflow_result',
                workflow_id: operation.result_reference.workflow_id,
                task_id: operation.result_reference.task_id,
              }]
            : [],
          operation.warnings,
        )
        return artifact ? [artifact] : []
      })
      if (artifacts.length) {
        setWorkspaceArtifacts((current) => mergeArtifacts(current, artifacts))
        setActiveVisualizationId(artifacts[artifacts.length - 1].id)
        setWorkspaceMode('visualization')
        setMobilePanel('canvas')
      }
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setRunningAnalyticsPlan(false)
    }
  }

  const structuredReportCapabilities = analyticsCapabilities.filter(
    (item) => item.workflow_report_result,
  )
  const selectedAnalyticsCapability = analyticsCapabilities.find(
    (item) => item.operation === analyticsOperation,
  )

  const lastAssistant = [...messages].reverse().find((item) => item.role === 'assistant')
  const lastSteps = lastAssistant?.metadata?.tool_activities ?? []
  const stepsSucceeded = lastSteps.filter((step) => step.status === 'succeeded').length
  const stepsFailed = lastSteps.filter((step) => step.status === 'failed').length
  const providerLabel = providerStatus ? providerStatus.status.replaceAll('_', ' ') : 'checking'
  const hasDatasetContext = Boolean(
    pendingSource || datasetId || conversation?.dataset_id || selectedTable,
  )
  const datasetName = pendingSource?.file?.name || datasetContext?.name
    || datasets.find((dataset) => String(dataset.id) === String(datasetId))?.name
    || 'this dataset'
  const exampleGoals = datasetContext?.suggestions ?? (hasDatasetContext
    ? [`Summarize ${datasetName}.`, ...DATASET_EXAMPLE_GOALS]
    : GENERAL_EXAMPLE_GOALS)

  if (!active) return null

  const visualizationOpen = workspaceMode === 'visualization'
  const visibleAssistant = !visualizationOpen || assistantOpen
  const visibleMessages = pendingPrompt
    ? [...messages, { id: 'pending-prompt', role: 'user', content: pendingPrompt }]
    : messages
  function openAssistant() {
    setAssistantOpen(true)
    setMobilePanel('assistant')
  }

  return (
    <section
      className={`conversation-workspace${visualizationOpen ? ' is-visualization' : ''}${datasetContext ? ' is-dataset-chat' : ''}`}
      data-mobile-panel={mobilePanel}
      data-data-hidden={!dataExplorerOpen}
      data-assistant-hidden={!visibleAssistant}
      aria-label="InsightOS assistant"
      aria-busy={loading}
    >
      <DataExplorer
        key={`scope-${projectId}-${datasetId}`}
        projects={projects}
        datasets={datasets}
        projectId={projectId}
        datasetId={datasetId}
        conversationActive={Boolean(conversation)}
        active={visualizationOpen}
        open={dataExplorerOpen}
        onProjectChange={(value) => {
          if (datasetContext) {
            datasetContext.onProjectChange(value)
            return
          }
          setProjectId(value)
          setDatasetId('')
          setSelectedTable(null)
        }}
        onDatasetChange={(value) => {
          if (datasetContext) {
            datasetContext.onDatasetChange(value)
            return
          }
          setDatasetId(value)
          setSelectedTable(null)
        }}
        selectedTable={selectedTable}
        onSelectTable={(table) => {
          setSelectedTable(table)
          setWorkspaceMode('visualization')
          setMobilePanel('canvas')
        }}
        onClose={() => {
          setDataExplorerOpen(false)
          setMobilePanel('canvas')
        }}
      />
      {visualizationOpen && (
        <VisualizationCanvas
          artifacts={workspaceArtifacts}
          activeArtifactId={activeVisualizationId}
          onSelectArtifact={setActiveVisualizationId}
          selectedTable={selectedTable}
          conversationScopeFixed={Boolean(conversation)}
          onSave={(reference) => {
            openAssistant()
            beginAnalyticsSave(reference)
          }}
          onReturnToConversation={() => {
            setWorkspaceMode('conversation')
            openAssistant()
          }}
          onOpenDataExplorer={() => {
            setDataExplorerOpen(true)
            setMobilePanel('data')
          }}
          dataExplorerOpen={dataExplorerOpen}
          assistantOpen={assistantOpen}
          onOpenAssistant={openAssistant}
        />
      )}
      <div className="conversation-main" hidden={!visibleAssistant}>
        <header className="conversation-header">
          <div className="assistant-workspace-identity">
            <span className="assistant-workspace-mark" aria-hidden="true">✦</span>
            <div className="assistant-workspace-heading">
              <p className="eyebrow">{datasetContext ? `Analyzing ${datasetName}` : 'InsightOS · Business intelligence'}</p>
              {conversation && <h2>{conversation.title}</h2>}
            </div>
          </div>
          <div className="conversation-header-actions">
            {(workspaceArtifacts.length > 0 || selectedTable) && workspaceMode === 'conversation' && (
              <button
                className="conversation-history-button"
                type="button"
                onClick={() => {
                  setWorkspaceMode('visualization')
                  setMobilePanel('canvas')
                }}
              >
                Open workspace
              </button>
            )}
            {providerStatus && (
              <span className={`provider-status provider-${providerStatus.status}`}>
                <span className="provider-dot" />
                {providerLabel}
              </span>
            )}
            {visualizationOpen && (
              <button
                type="button"
                className="adaptive-icon-button"
                aria-label="Close Assistant"
                title="Close Assistant"
                onClick={() => {
                  setAssistantOpen(false)
                  setMobilePanel('canvas')
                }}
              >
                <span aria-hidden="true">×</span>
              </button>
            )}
          </div>
        </header>
        {providerStatus?.message && !['healthy', 'configured'].includes(providerStatus.status) && (
          <p className="provider-notice" role="status">{providerStatus.message}</p>
        )}
        {error && <p className="conversation-error" role="alert">{error}</p>}
        {saveNotice && <p className="save-notice" role="status">{saveNotice}</p>}

        <div className="conversation-transcript">
          <div className="conversation-messages" aria-live="polite" ref={messageViewportRef} onScroll={updateScrollPosition}>
            <div className="conversation-thread" ref={messageThreadRef}>
              {hasOlderMessages && (
                <button className="text-button" type="button" onClick={loadOlderMessages}>
                  Load older messages
                </button>
              )}
              {!conversation && !pendingPrompt && (
                <div className="assistant-welcome">
                  <div className="assistant-hero">
                    <span className="assistant-hero-mark insight-mark" aria-hidden="true" />
                    {datasetContext ? <h2>What would you like to do with your data?</h2> : <h1>What can I help you with?</h1>}
                    <p className="assistant-welcome-description">
                      {hasDatasetContext
                        ? `Explore ${datasetName} with a question or choose a suggestion below.`
                        : 'Ask a general question about data or business, or add a dataset whenever you are ready.'}
                    </p>
                  </div>
                  <div className="assistant-example-goals" aria-label="Example goals">
                    {exampleGoals.map((goal) => (
                      <button
                        key={goal}
                        className="example-goal-chip"
                        type="button"
                        onClick={() => {
                          setDraft(goal)
                          composerInputRef.current?.focus()
                        }}
                      >
                        {goal}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {conversation && visibleMessages.length === 0 && (
                <div className="conversation-empty conversation-empty-active">
                  <p>
                    {hasDatasetContext
                      ? `What would you like to learn from ${datasetName}?`
                      : 'What would you like to understand about business or data?'}
                  </p>
                  <div className="assistant-example-goals" aria-label="Example goals">
                    {exampleGoals.map((goal) => (
                      <button
                        key={goal}
                        className="example-goal-chip"
                        type="button"
                        onClick={() => {
                          setDraft(goal)
                          composerInputRef.current?.focus()
                        }}
                      >
                        {goal}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {visibleMessages.map((message) => {
                const executionStatus = message.metadata?.execution_status
                const results = structuredResults(message)
                const visibleResults = results.filter((result) => !INTERNAL_CHAT_RESULTS.has(result.tool)
                  && result.status !== 'failed' && result.status !== 'blocked')
                const content = message.role === 'assistant'
                  ? assistantMessageText(message, results)
                  : message.content
                const isFailedAssistantMessage = content !== UNSUPPORTED_CHAT_MESSAGE
                  && ['failed', 'provider_unavailable'].includes(executionStatus)

                return (
                  <article className={`chat-message chat-${message.role}`} key={message.id}>
                    <p className="chat-role"><span className="chat-avatar" aria-hidden="true">{message.role === 'assistant' ? '✦' : 'Y'}</span>{message.role === 'assistant' ? 'InsightOS' : 'You'}</p>
                    <p
                      className={`chat-content ${isFailedAssistantMessage ? 'chat-error' : ''}`}
                      role={isFailedAssistantMessage ? 'alert' : undefined}
                    >
                      {content}
                    </p>
                    {executionStatus === 'partial' && (!message.metadata?.error_code
                      || visibleResults.some((result) => result.status === 'succeeded')) && (
                      <p className="chat-warning">Partial result</p>
                    )}
                    {executionStatus === 'completed' && (
                      <ToolActivityTimeline activities={message.metadata?.tool_activities} />
                    )}
                    {visibleResults.map((result, index) => (
                      <StructuredResultCard
                        key={`${result.tool ?? result.type ?? 'result'}-${index}`}
                        result={result.tool === 'cleaning_plan' && result.data
                          ? {
                            ...result,
                            data: {
                              ...result.data,
                              confirmationSubmitted: submittedCleaningPlans.has(String(result.data.id)),
                              approvalSuperseded: message.id !== latestAssistantMessageId,
                            },
                          }
                          : result}
                        onSave={beginAnalyticsSave}
                        onConfirmCleaning={async (plan) => {
                          const key = String(plan.id)
                          if (cleaningConfirmations.current.has(key)) return true
                          cleaningConfirmations.current.add(key)
                          setSubmittedCleaningPlans((current) => new Set([...current, key]))
                          const completed = await submitMessage(
                            null, `Confirm cleaning plan ${plan.id} ${plan.plan_fingerprint}`, { confirmCleaning: true },
                          )
                          if (!completed) {
                            cleaningConfirmations.current.delete(key)
                            setSubmittedCleaningPlans((current) => new Set([...current].filter((id) => id !== key)))
                          }
                          return Boolean(completed)
                        }}
                        showCharts={workspaceMode !== 'visualization'}
                      />
                    ))}
                  </article>
                )
              })}
              {sending && (
                <div className="sending-indicator" role="status">
                  <span className="sending-dot" /><span className="sending-dot" /><span className="sending-dot" />
                  <span>
                    {longModelWait
                      ? 'Still working — the complete response will appear after validation.'
                      : `${sendingPhase}…`}
                  </span>
                </div>
              )}
            </div>
          </div>
          {showJumpToLatest && (
            <button type="button" className="chat-jump-latest" onClick={scrollToLatest}>
              <span aria-hidden="true">↓</span> Jump to latest
            </button>
          )}
        </div>

        {pendingAnalyticsSave && (
          <form className="conversation-composer" onSubmit={saveAnalyticsResult}>
            <label>
              Save this report to dashboard
              <select
                value={analyticsSaveTarget}
                onChange={(event) => setAnalyticsSaveTarget(event.target.value)}
              >
                {dashboardOptions.map((item) => (
                  <option key={item.id} value={item.id}>{item.title}</option>
                ))}
                <option value="__create_dashboard__">Create a new dashboard</option>
              </select>
            </label>
            {analyticsSaveTarget === '__create_dashboard__' && (
              <label>
                New dashboard name
                <input
                  value={newDashboardTitle}
                  onChange={(event) => setNewDashboardTitle(event.target.value)}
                  maxLength={120}
                  required
                />
              </label>
            )}
            <button
              className="button button-primary"
              type="submit"
              disabled={savingAnalytics || (
                analyticsSaveTarget === '__create_dashboard__'
                && !newDashboardTitle.trim()
              )}
            >
              {savingAnalytics ? 'Saving…' : 'Save verified report'}
            </button>
            <button
              className="button button-secondary"
              type="button"
              onClick={() => setPendingAnalyticsSave(null)}
              disabled={savingAnalytics}
            >
              Cancel
            </button>
          </form>
        )}

        {workspaceArtifacts.filter((artifact) => artifact.id === activeVisualizationId && artifact.dashboardRevision).map((artifact) => (
          <label key={artifact.id}>
            <input type="checkbox" checked={revisionTarget === artifact.dashboardId} disabled={sending}
              onChange={(event) => setRevisionTarget(event.target.checked ? artifact.dashboardId : null)} />
            Revise active dashboard
          </label>
        ))}
        {retrySubmission && retrySubmission.conversationId === conversation?.id && (
          <button type="button" className="text-button" disabled={sending}
            onClick={() => submitMessage(null, retrySubmission.content, { retry: retrySubmission })}>
            Retry previous request
          </button>
        )}
        <ConversationComposer
          draft={pendingPrompt ? '' : draft}
          sending={sending || restoringDatasetConversation}
          submitDisabled={datasetContext?.sourceBlocked}
          onDraftChange={setDraft}
          onSubmit={submitMessage}
          inputRef={composerInputRef}
          selectedSource={pendingSource}
          sourceLabel={datasets.find((item) => String(item.id) === datasetId)?.name}
          allowFileUpload={!datasetContext}
          onSourceChange={datasetContext ? undefined : (file) => setPendingSource(file ? { file } : null)}
          contextControls={(
            <div className="composer-data-context" aria-label="Data context">
              <label className="context-select">
                <span>Project</span>
                <select
                  aria-label="Project context"
                  value={projectId}
                  onChange={(event) => {
                    if (datasetContext) {
                      datasetContext.onProjectChange(event.target.value)
                      return
                    }
                    setProjectId(event.target.value)
                    setDatasetId('')
                    setSelectedTable(null)
                    setPendingSource(null)
                  }}
                  disabled={sending}
                >
                  {!datasetContext && <option value="">All available projects</option>}
                  {projects.map((project) => (
                    <option key={project.id} value={project.id}>{project.name}</option>
                  ))}
                </select>
              </label>
              {projectId && (
                <label className="context-select">
                  <span>Dataset</span>
                  <select
                    aria-label="Dataset context"
                    value={datasetId}
                    onChange={(event) => {
                      if (datasetContext) {
                        datasetContext.onDatasetChange(event.target.value)
                        return
                      }
                      setDatasetId(event.target.value)
                      setSelectedTable(null)
                      setPendingSource(null)
                    }}
                    disabled={sending}
                  >
                    {!datasetContext && <option value="">All datasets in project</option>}
                    {datasets.map((dataset) => (
                      <option key={dataset.id} value={dataset.id}>{dataset.name}</option>
                    ))}
                  </select>
                </label>
              )}
              {conversation && (
                <span className="conversation-scope-locked" role="note">
                  Changing the source starts a new conversation when you send.
                </span>
              )}
            </div>
          )}
        />
        <p className="conversation-disclaimer">
          Analysis results are deterministic where supported. Model-generated interpretations may be incomplete; verify results against source data.
        </p>

        <details className="assistant-advanced">
          <summary>Advanced options &amp; run details</summary>
          <div className="assistant-advanced-content">
        {providerStatus?.configured_models && (
          <ModelRoles
            models={providerStatus.configured_models}
            modelStatuses={providerStatus.model_statuses}
          />
        )}
        <details className="advanced-analytics-panel">
          <summary>Advanced analytics</summary>
          <div className="advanced-analytics-body">
            <section className="structured-chat-result" aria-label="Unified analytics workflow" style={{ border: 'none', padding: 0 }}>
              <p className="muted">
                Select a registered evidence-report operation and provide its validated parameters as JSON.
                The operation runs through the persisted workflow system; it does not invoke a model.
              </p>
              {capabilityError && (
                <p className="conversation-error" role="alert">
                  Analytics capabilities could not be loaded: {capabilityError}
                </p>
              )}
              {structuredReportCapabilities.length > 0 ? (
                <form className="conversation-composer" onSubmit={submitStructuredAnalytics}>
                  <label>
                    Evidence-report operation
                    <select
                      value={analyticsOperation}
                      onChange={(event) => {
                        setAnalyticsOperation(event.target.value)
                        setAnalyticsExecution(null)
                        setPendingAnalyticsSave(null)
                      }}
                      disabled={runningAnalytics}
                    >
                      {structuredReportCapabilities.map((capability) => (
                        <option key={capability.operation} value={capability.operation}>
                          {capability.operation.replaceAll('_', ' ')}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="visually-hidden" htmlFor="analytics-parameters">
                    Operation parameters as JSON
                  </label>
                  <textarea
                    id="analytics-parameters"
                    value={analyticsParameters}
                    onChange={(event) => setAnalyticsParameters(event.target.value)}
                    maxLength={4096}
                    placeholder="Paste an object matching the selected operation schema."
                    rows={5}
                    spellCheck="false"
                    aria-describedby="analytics-parameter-schema"
                    disabled={runningAnalytics}
                  />
                  <button
                    className="button button-primary"
                    type="submit"
                    disabled={runningAnalytics || !analyticsOperation}
                  >
                    {runningAnalytics ? 'Running workflow…' : 'Run structured analytics'}
                  </button>
                </form>
              ) : !capabilityError && analyticsCapabilities.length === 0 ? (
                <p className="muted">Loading registered analytics capabilities…</p>
              ) : !capabilityError ? (
                <p className="muted">
                  Registered analytics capabilities are available through existing paths, but no report operation is enabled for structured workflow submission.
                </p>
              ) : null}
              {selectedAnalyticsCapability && (
                <>
                  <p className="muted">{selectedAnalyticsCapability.description}</p>
                  <details className="structured-chat-result">
                    <summary>Registered analytics capabilities ({analyticsCapabilities.length})</summary>
                    {analyticsCapabilities.map((capability) => (
                      <article key={capability.operation}>
                        <strong>{capability.operation}</strong>
                        <p>{capability.description}</p>
                        <p className="muted">
                          {capability.source_scope} · {capability.execution_kind} · outputs:{' '}
                          {capability.supported_outputs.join(', ')} ·{' '}
                          {capability.workflow_report_result
                            ? 'available in this workflow'
                            : 'available through its existing registered path'}
                        </p>
                      </article>
                    ))}
                  </details>
                  <details id="analytics-parameter-schema" className="structured-chat-result">
                    <summary>Parameter schema</summary>
                    <pre>{JSON.stringify(selectedAnalyticsCapability.parameter_schema, null, 2)}</pre>
                  </details>
                </>
              )}
              {analyticsExecution && (
                <div className="structured-chat-result" aria-live="polite">
                  <strong>
                    Workflow {analyticsExecution.workflow_id}
                    {analyticsExecution.task_id && ` · task ${analyticsExecution.task_id}`}
                  </strong>
                  <p>
                    {analyticsExecution.operation.replaceAll('_', ' ')} · workflow{' '}
                    {analyticsExecution.workflow_status} · operation {analyticsExecution.task_status}
                  </p>
                  {analyticsExecution.summary && <p>{analyticsExecution.summary}</p>}
                  {analyticsExecution.error_code && (
                    <p className="conversation-error" role="alert">
                      {analyticsExecution.error_code}
                    </p>
                  )}
                  {analyticsExecution.result && (
                    <>
                      {analyticsExecution.source_references?.length > 0 && (
                        <details className="structured-chat-result">
                          <summary>Verified sources</summary>
                          {analyticsExecution.source_references.map((source) => (
                            <p key={`${source.dataset_id}-${source.file_id}-${source.table_index}`}>
                              {source.alias ?? 'source'} · dataset {source.dataset_id} · file {source.file_id} ·
                              {' '}table {source.table_index} · source {source.source_fingerprint} ·
                              {' '}artifact {source.normalized_artifact_sha256}
                            </p>
                          ))}
                        </details>
                      )}
                      <p className="muted">
                        Result SHA-256 {analyticsExecution.result_sha256} · provenance{' '}
                        {analyticsExecution.provenance?.operation_id}
                      </p>
                      {analyticsExecution.result.summary && (
                        <details className="result-technical">
                          <summary>Summary</summary>
                          <pre>{JSON.stringify(analyticsExecution.result.summary, null, 2)}</pre>
                        </details>
                      )}
                      {workspaceMode !== 'visualization' && analyticsExecution.result.charts?.map((chart) => (
                        <ChartCard
                          chart={chart}
                          key={`${chart.title}-${chart.x_field}-${chart.y_field}`}
                        />
                      ))}
                      {workspaceMode !== 'visualization' && analyticsExecution.result.findings?.slice(0, 20).map((finding) => (
                        <p key={finding.id}>{finding.statement}</p>
                      ))}
                      {analyticsExecution.warnings?.map((warning, index) => (
                        <p className="chat-warning" key={`${warning}-${index}`}>{warning}</p>
                      ))}
                    </>
                  )}
                </div>
              )}
            </section>
          </div>
        </details>

        <details className="advanced-analytics-panel">
          <summary>Advanced: Multi-operation analytics plan</summary>
          <div className="advanced-analytics-body">
            <section className="structured-chat-result" aria-label="Multi-operation analytics plan" style={{ border: 'none', padding: 0 }}>
              <p className="muted">
                Submit up to {analyticsPlanLimits?.maximum_operations ?? 5} registered evidence-report
                operations, with dependency ordering up to {analyticsPlanLimits?.maximum_dependency_depth ?? 4}
                {' '}operations deep. Dependencies gate execution only; report outputs cannot be passed as inputs.
                A failed operation does not prevent unrelated operations from running.
              </p>
              <form className="conversation-composer" onSubmit={submitAnalyticsPlan}>
                <label htmlFor="analytics-plan-json">Analytics plan as JSON</label>
                <textarea
                  id="analytics-plan-json"
                  value={analyticsPlanDraft}
                  onChange={(event) => setAnalyticsPlanDraft(event.target.value)}
                  maxLength={32 * 1024}
                  rows={8}
                  spellCheck="false"
                  placeholder={'{"operations":[{"operation_id":"report","operation":"generate_evidence_report","parameters":{},"depends_on":[]}]}'}
                  disabled={runningAnalyticsPlan}
                />
                <button
                  className="button button-primary"
                  type="submit"
                  disabled={runningAnalyticsPlan || analyticsCapabilities.length === 0}
                >
                  {runningAnalyticsPlan ? 'Running plan…' : 'Validate and run plan'}
                </button>
              </form>
              {analyticsPlanExecution && (
                <div aria-live="polite">
                  <h5>
                    Plan {analyticsPlanExecution.plan_id} · {analyticsPlanExecution.status}
                  </h5>
                  <p className="muted">
                    {analyticsPlanExecution.operations.length} persisted operation(s)
                    {analyticsPlanExecution.status === 'partial'
                      ? ' · successful results can be saved individually'
                      : ''}
                  </p>
                  {analyticsPlanExecution.operations.map((operation) => (
                    <article
                      className="structured-chat-result"
                      aria-label={`Operation ${operation.operation_id}: ${operation.status}`}
                      key={operation.operation_id}
                    >
                      <strong>
                        {operation.operation_id} · {operation.operation.replaceAll('_', ' ')} ·{' '}
                        {operation.status}
                      </strong>
                      <p className="muted">
                        Depends on: {operation.depends_on.length
                          ? operation.depends_on.join(', ')
                          : 'none'}
                      </p>
                      {operation.error_code && (
                        <p className="conversation-error" role="status">
                          {operation.error_code}{operation.reason ? ` · ${operation.reason}` : ''}
                        </p>
                      )}
                      {operation.result && (
                        <>
                          <p className="muted">
                            Result SHA-256 {operation.result_reference?.result_sha256 ?? 'unavailable'} · provenance{' '}
                            {operation.provenance?.operation_id ?? 'unavailable'}
                          </p>
                          {operation.source_references.map((source) => (
                            <p className="muted" key={`${source.dataset_id}-${source.file_id}-${source.table_index}`}>
                              {source.alias} · dataset {source.dataset_id} · file {source.file_id} ·
                              {' '}table {source.table_index} · source {source.source_fingerprint} ·
                              {' '}artifact {source.normalized_artifact_sha256}
                            </p>
                          ))}
                          {workspaceMode !== 'visualization' && operation.result.charts?.map((chart) => (
                            <ChartCard
                              chart={chart}
                              key={`${chart.title}-${chart.x_field}-${chart.y_field}`}
                            />
                          ))}
                          {workspaceMode !== 'visualization' && operation.result.findings?.slice(0, 20).map((finding) => (
                            <p key={finding.id}>{finding.statement}</p>
                          ))}
                          {operation.warnings.map((warning, index) => (
                            <p className="chat-warning" key={`${warning}-${index}`}>{warning}</p>
                          ))}
                          {operation.status === 'completed'
                            && operation.result_reference
                            && typeof operation.result_reference.workflow_id === 'string'
                            && typeof operation.result_reference.task_id === 'string' && (
                              <button
                                className="button button-secondary"
                                type="button"
                                onClick={() => beginAnalyticsSave({
                                  workflow_id: operation.result_reference.workflow_id,
                                  task_id: operation.result_reference.task_id,
                                })}
                              >
                                Save verified result to dashboard
                              </button>
                          )}
                        </>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </section>
          </div>
        </details>
      <details className="advanced-agent-details">
        <summary>Assistant details</summary>
        <aside className="agent-rail" aria-label="Advanced assistant details">
        <section className="rail-section">
          <h3>Data boundary</h3>
          <p className="rail-hint">The agent only reads data inside this scope.</p>
        </section>

        <section className="rail-section">
          <h3>Current run</h3>
          {sending ? (
            <p className="rail-run is-active"><span className="sending-dot" /> Executing tools…</p>
          ) : lastSteps.length ? (
            <p className="rail-run">
              {lastSteps.length} step{lastSteps.length === 1 ? '' : 's'}
              {' · '}{stepsSucceeded} ok{stepsFailed ? ` · ${stepsFailed} failed` : ''}
            </p>
          ) : (
            <p className="rail-hint">No tools have run in this conversation yet.</p>
          )}
        </section>

        <section className="rail-section">
          <h3>Verified tools</h3>
          {capabilityError ? (
            <p className="rail-hint">Live tool list unavailable until a workspace profile exists.</p>
          ) : analyticsCapabilities.length === 0 ? (
            <p className="rail-hint">Loading registered tools…</p>
          ) : (
            <ul className="rail-tools">
              {analyticsCapabilities.slice(0, 8).map((capability) => (
                <li key={capability.operation} title={capability.description}>
                  <span className="rail-tool-dot" aria-hidden="true" />
                  {capability.operation.replaceAll('_', ' ')}
                </li>
              ))}
            </ul>
          )}
          <p className="rail-hint">Typed arguments, bounded results, no shell or filesystem access.</p>
        </section>

        <section className="rail-section">
          <h3>Model</h3>
          <ProviderBadge status={providerStatus} message={providerStatus?.message} />
          <p className="rail-hint">Model tool selection is unverified. Data-workspace tools work without a model.</p>
        </section>
      </aside>
      </details>
          </div>
        </details>
      </div>
      {visualizationOpen && (
        <nav className="adaptive-mobile-panel-switcher" aria-label="Workspace panels">
          {[
            { id: 'data', label: 'Data' },
            { id: 'canvas', label: 'Canvas' },
            { id: 'assistant', label: 'Assistant' },
          ].map((panel) => (
            <button
              type="button"
              key={panel.id}
              className={mobilePanel === panel.id ? 'is-active' : ''}
              aria-pressed={mobilePanel === panel.id}
              onClick={() => {
                if (panel.id === 'data') setDataExplorerOpen(true)
                if (panel.id === 'assistant') setAssistantOpen(true)
                setMobilePanel(panel.id)
              }}
            >
              {panel.label}
            </button>
          ))}
        </nav>
      )}
    </section>
  )
}

export default ConversationWorkspace
