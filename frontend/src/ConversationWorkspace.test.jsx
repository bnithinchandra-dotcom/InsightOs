import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useState } from 'react'
import ConversationWorkspace, { CleaningArtifactCard, StructuredResultCard, assistantMessageText, toVisualizationArtifact } from './ConversationWorkspace'

const conversation = {
  id: 12,
  title: 'Summarize data',
  status: 'Active',
  project_id: null,
  dataset_id: null,
  created_at: '2026-10-19T10:00:00',
  updated_at: '2026-10-19T10:00:00',
}

function jsonResponse(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('conversation workspace', () => {
  it('disables a cleaning confirmation after the first click', () => {
    const confirm = vi.fn()
    render(<StructuredResultCard
      result={{
        tool: 'cleaning_plan',
        status: 'succeeded',
        data: {
          id: 11,
          plan_fingerprint: 'a'.repeat(64),
          status: 'Requested',
          preview: { rows_before: 27901, rows_after: 27901, columns_before: 18, columns_after: 18, expected_behavior: [] },
          expires_at: '2026-12-24T12:00:00Z',
        },
      }}
      onConfirmCleaning={confirm}
    />)
    const button = screen.getByRole('button', { name: 'Confirm and create cleaned file' })
    fireEvent.click(button)
    fireEvent.click(button)
    expect(confirm).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('button', { name: 'Confirmation submitted' }).disabled).toBe(true)
  })
  it('keeps the first answer visible when My Data records the new conversation URL', async () => {
    const scopedConversation = { ...conversation, project_id: 3, dataset_id: 27 }
    const datasetContext = { projectId: '3', datasetId: '27', fileId: 40, name: 'Sales', suggestions: [] }
    const originalFetch = globalThis.fetch
    const requests = vi.fn(async (input, options = {}) => {
      const { pathname } = new URL(String(input), window.location.origin)
      if (pathname === '/api/v1/projects') return jsonResponse([{ id: 3, name: 'Sales project' }])
      if (pathname === '/api/v1/projects/3/datasets') return jsonResponse([{ id: 27, name: 'Sales' }])
      if (pathname === '/api/v1/chat/conversations' && options.method === 'POST') {
        expect(JSON.parse(options.body)).toEqual({ project_id: 3, dataset_id: 27, file_id: 40 })
        return jsonResponse(scopedConversation, 201)
      }
      if (pathname === '/api/v1/chat/conversations/12/messages' && options.method === 'POST') {
        expect(JSON.parse(options.body).file_id).toBe(40)
        return jsonResponse({
          conversation: scopedConversation,
          user_message: { id: 22, sequence: 1, role: 'user', content: 'How many rows?' },
          assistant_message: { id: 23, sequence: 2, role: 'assistant', content: 'Verified: 100 rows.' },
        })
      }
      return originalFetch(input, options)
    })
    globalThis.fetch = requests
    function MyDataChat() {
      const [id, setId] = useState(null)
      return <ConversationWorkspace datasetContext={datasetContext} selectedConversationId={id}
        onConversationCreated={(item) => setId(item.id)} />
    }
    render(<MyDataChat />)
    fireEvent.change(screen.getByRole('textbox', { name: 'Your message' }), { target: { value: 'How many rows?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
    expect(await screen.findByText('Verified: 100 rows.')).toBeTruthy()
    expect(requests.mock.calls.some(([url]) => /\/conversations\/12\?/.test(String(url)))).toBe(false)
  })

  it('does not restore a conversation from a different dataset in embedded chat', async () => {
    globalThis.fetch.mockImplementation(async (input) => {
      const { pathname } = new URL(String(input), window.location.origin)
      if (pathname === '/api/v1/chat/conversations/12') {
        return jsonResponse({ ...conversation, project_id: 3, dataset_id: 99, messages: [] })
      }
      if (pathname === '/api/v1/projects') return jsonResponse([{ id: 3, name: 'Sales project' }])
      if (pathname === '/api/v1/projects/3/datasets') return jsonResponse([{ id: 27, name: 'Sales' }])
      return jsonResponse({ operations: [], status: 'healthy' })
    })
    render(<ConversationWorkspace selectedConversationId={12}
      datasetContext={{ projectId: '3', datasetId: '27', name: 'Sales' }} />)
    expect(await screen.findByText('This conversation belongs to a different dataset.')).toBeTruthy()
    expect(screen.getByText('Analyzing Sales')).toBeTruthy()
  })

  it('does not duplicate project and dataset loads in embedded My Data chat', async () => {
    const requests = vi.fn(async (input) => {
      const { pathname } = new URL(String(input), window.location.origin)
      if (pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'none', status: 'not_configured', model: null })
      }
      if (pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({ operations: [], plan_limits: null })
      }
      if (pathname === '/api/v1/chat/conversations/12') {
        return jsonResponse({ ...conversation, project_id: 3, dataset_id: 27, messages: [] })
      }
      return jsonResponse([])
    })
    globalThis.fetch = requests
    render(<ConversationWorkspace selectedConversationId={12}
      datasetContext={{ projectId: '3', datasetId: '27', name: 'Sales', suggestions: [] }} />)
    await screen.findByText('Analyzing Sales')
    await waitFor(() => {
      expect(requests.mock.calls.some(([url]) => String(url).includes('/api/v1/projects'))).toBe(false)
    })
  })
  it('shows an explicit workflow deadline failure', () => {
    expect(assistantMessageText({ content: 'The workflow deadline expired.', metadata: {
      execution_status: 'failed', error_code: 'workflow_deadline_exceeded',
    } }, [])).toBe('This request reached its time limit. Start a new request to try again.')
  })
  it('shows requested P90 without an explicitly excluded mean in the EDA canvas', () => {
    const artifact = toVisualizationArtifact('p90', 'run_eda_analysis', {
      result: { status: 'completed', rows_analyzed: 4, columns: [{
        name: 'amount', statistics: { minimum: 10, maximum: 40, mean: 25,
          percentiles_linear: { '90.0': 37 } },
      }] },
    }, 'EDA completed.', [], [], 'Calculate P90 for amount. Do not report the mean.')
    expect(artifact.metrics).toEqual([
      { label: 'Rows analyzed', value: 4 },
      { label: 'amount · P90', value: 37 },
    ])
  })
  beforeEach(() => {
    sessionStorage.clear()
    globalThis.fetch = vi.fn(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations' && options.method === 'POST') {
        return jsonResponse(conversation, 201)
      }
      if (url.pathname === '/api/v1/chat/conversations' && options.method !== 'POST') {
        return jsonResponse([])
      }
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({
          provider: 'none',
          status: 'not_configured',
          model: null,
          message: 'Provider is not configured.',
        })
      }
      if (url.pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({
          operations: [{
            operation: 'generate_evidence_report',
            description: 'Generate deterministic evidence reports.',
            source_scope: 'multiple_datasets',
            execution_kind: 'deterministic',
            supported_outputs: ['summary', 'findings', 'charts', 'provenance'],
            workflow_report_result: true,
            plan_eligible: true,
            dependency_ordering: true,
            supported_result_references: [],
            parameter_schema: {
              type: 'object',
              properties: { sources: { type: 'array' } },
              required: ['sources'],
            },
          }],
          plan_limits: {
            maximum_operations: 5,
            maximum_dependency_depth: 4,
            supports_result_handoffs: false,
          },
        })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === `/api/v1/chat/conversations/${conversation.id}`) {
        return jsonResponse({
          ...conversation,
          total_messages: 0,
          limit: 25,
          offset: 0,
          messages: [],
        })
      }
      if (url.pathname === `/api/v1/chat/conversations/${conversation.id}/messages`) {
        return jsonResponse({
          conversation: { ...conversation, status: 'Active' },
          user_message: {
            id: 22,
            sequence: 1,
            role: 'user',
            content: 'Show my profile',
            created_at: '2026-10-19T10:01:00',
          },
          assistant_message: {
            id: 23,
            sequence: 2,
            role: 'assistant',
            content: 'The stored profile is ready.',
            metadata: {
              execution_status: 'completed',
              tool_activities: [{
                tool_name: 'get_profile',
                label: 'Reviewing a data profile',
                status: 'succeeded',
                summary: 'Retrieved the stored dataset profile.',
              }],
              structured_results: [],
              warnings: [],
            },
            created_at: '2026-10-19T10:01:01',
          },
          execution_status: 'completed',
          tool_activities: [],
          structured_results: [],
          warnings: [],
          error_code: null,
        })
      }
      return jsonResponse({ detail: `Unexpected request: ${url.pathname}` }, 500)
    })
  })

  afterEach(() => {
    cleanup()
    vi.useRealTimers()
  })

  it('shows long-wait progress without rendering partial responses', async () => {
    const defaultFetch = globalThis.fetch.getMockImplementation()
    let releaseResponse
    globalThis.fetch.mockImplementation((input, options = {}) => {
      const { pathname } = new URL(String(input), window.location.origin)
      if (pathname === `/api/v1/chat/conversations/${conversation.id}/messages`) {
        return new Promise((resolve) => {
          releaseResponse = () => resolve(defaultFetch(input, options))
        })
      }
      return defaultFetch(input, options)
    })

    render(<ConversationWorkspace />)
    const input = await screen.findByLabelText('Your message')
    const viewport = input.closest('.conversation-main').querySelector('.conversation-messages')
    Object.defineProperties(viewport, {
      scrollHeight: { value: 600, configurable: true },
      clientHeight: { value: 200, configurable: true },
    })
    vi.useFakeTimers()
    fireEvent.change(input, { target: { value: 'Explain what data means.' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
    await act(async () => {
      await Promise.resolve()
      await Promise.resolve()
    })

    expect(screen.getByText('Waiting for a complete, validated response…')).toBeTruthy()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(15000)
    })
    expect(screen.getByText(
      'Still working — the complete response will appear after validation.',
    )).toBeTruthy()
    expect(screen.queryByText('The stored profile is ready.')).toBeNull()
    expect(within(viewport).getByText('Explain what data means.')).toBeTruthy()
    expect(viewport.scrollTop).toBe(600)

    viewport.scrollTop = 20
    fireEvent.scroll(viewport)
    expect(screen.getByRole('button', { name: 'Jump to latest' })).toBeTruthy()

    await act(async () => {
      releaseResponse()
      await Promise.resolve()
    })
    expect(viewport.scrollTop).toBe(20)
    fireEvent.click(screen.getByRole('button', { name: 'Jump to latest' }))
    expect(viewport.scrollTop).toBe(600)
  })

  it('uploads a source from the plus menu and opens Visualization for verified EDA', async () => {
    const scope = { ...conversation, project_id: 31, dataset_id: 42, selected_file_id: 7, selected_file_version: 2 }
    const defaultFetch = globalThis.fetch.getMockImplementation()
    const steps = []
    globalThis.fetch.mockImplementation((input, options = {}) => {
      const { pathname } = new URL(String(input), window.location.origin)
      if (pathname === '/api/v1/projects') {
        return jsonResponse([{ id: 31, name: 'Chat uploads' }])
      }
      if (pathname === '/api/v1/projects/31/datasets') {
        if (options.method === 'POST') steps.push('dataset')
        const dataset = { id: 42, name: 'sample-sales.json' }
        return jsonResponse(options.method === 'POST' ? dataset : [dataset])
      }
      if (pathname === '/api/v1/datasets/42/files') {
        if (options.method === 'POST') {
          steps.push('upload')
          expect(options.body.get('file').name).toBe('sample-sales.json')
          return jsonResponse({ file: { id: 7, status: 'Ready' } })
        }
        return jsonResponse([])
      }
      if (pathname === '/api/v1/datasets/42/files/7/normalize') {
        steps.push('normalize')
        return jsonResponse({ status: 'Ready' })
      }
      if (pathname === '/api/v1/chat/conversations' && options.method === 'POST') {
        steps.push('conversation')
        expect(JSON.parse(options.body)).toEqual({ project_id: 31, dataset_id: 42, file_id: 7 })
        return jsonResponse(scope, 201)
      }
      if (pathname === '/api/v1/chat/conversations/12/messages') {
        steps.push('prompt')
        expect(JSON.parse(options.body)).toMatchObject({ file_id: 7, source_version: 2 })
        return jsonResponse({
          conversation: scope,
          user_message: { id: 21, role: 'user', content: 'Run univariate EDA on amount' },
          assistant_message: {
            id: 22, role: 'assistant', content: 'EDA completed.',
            metadata: {
              execution_status: 'completed',
              structured_results: [{
                tool: 'run_eda_analysis', status: 'succeeded', summary: 'EDA completed.',
                data: { result: { status: 'completed', rows_analyzed: 4, columns: [{
                  name: 'amount',
                  statistics: { minimum: 10, maximum: 40, mean: 25, histogram: { edges: [10, 25, 40], counts: [2, 2] } },
                }] } },
              }],
            },
          },
        })
      }
      return defaultFetch(input, options)
    })

    render(<ConversationWorkspace />)
    expect(screen.queryByLabelText('Data sources')).toBeNull()
    fireEvent.click(await screen.findByRole('button', { name: 'Add data' }))
    const sources = within(screen.getByLabelText('Data sources'))
    expect(sources.getByText('SQL Server').closest('[aria-disabled="true"]')).toBeTruthy()
    fireEvent.click(sources.getByRole('button', { name: /Sample data/ }))
    expect(screen.getByText('Ready to upload when you send')).toBeTruthy()
    expect(steps).toEqual([])
    fireEvent.change(screen.getByLabelText('Your message'), { target: { value: 'Run univariate EDA on amount' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    const canvas = within(await screen.findByLabelText('Visualization Canvas'))
    expect(canvas.getByText('amount · Mean')).toBeTruthy()
    expect(canvas.getByRole('img', { name: 'amount distribution' })).toBeTruthy()
    expect(steps).toEqual(['dataset', 'upload', 'normalize', 'conversation', 'prompt'])
    fireEvent.click(canvas.getByRole('button', { name: 'Close workspace' }))
    expect(screen.queryByLabelText('Visualization Canvas')).toBeNull()
  })

  it('keeps model configuration available and hides saved execution traces', async () => {
    const models = {
      orchestrator: 'qwen3:8b',
      data_intelligence: 'qwen3:4b-instruct',
      analytics_modelling: 'qwen3:4b-instruct',
      insights_visualization: 'qwen3:0.6b',
    }
    const modelStatuses = Object.fromEntries(
      Object.entries(models).map(([role, model]) => [role, {
        model,
        validation_status: role === 'orchestrator' ? 'validated' : 'candidate',
        availability: 'installed',
        resident: false,
      }]),
    )
    const defaultFetch = globalThis.fetch.getMockImplementation()
    globalThis.fetch.mockImplementation((input, options) => {
      const { pathname } = new URL(String(input), window.location.origin)
      if (pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({
          provider: 'ollama',
          status: 'healthy',
          configured_models: models,
          model_statuses: modelStatuses,
        })
      }
      if (pathname === `/api/v1/chat/conversations/${conversation.id}`) {
        return jsonResponse({
          ...conversation,
          total_messages: 3,
          messages: [{
            id: 23,
            role: 'assistant',
            content: 'EDA completed. Mean 25.',
            metadata: {
              structured_results: [{
                tool: 'orchestration_trace',
                summary: 'The workflow completed.',
                data: {
                  models,
                  stages: ['planning', 'data_understanding', 'analytics', 'presentation']
                    .map((phase) => ({ phase, status: 'completed' })),
                },
              }],
            },
          }, {
            id: 24,
            role: 'assistant',
            content: 'This chat path cannot compute totals.',
            metadata: {
              execution_status: 'failed',
              warnings: ['No registered chat tool computes the requested metric.'],
              structured_results: [{
                tool: 'orchestration_trace',
                summary: 'Internal run summary',
                data: { outcome: 'unsupported', contract_version: 1, task_id: 'private-task-id' },
              }],
            },
          }, {
            id: 25,
            role: 'assistant',
            content: 'Timed out after the report attempt.',
            metadata: {
              execution_status: 'partial',
              error_code: 'provider_timeout',
              structured_results: [
                { tool: 'list_files', status: 'succeeded', summary: 'Found 1 dataset file.' },
                { tool: 'generate_evidence_report', status: 'failed', error_code: 'invalid_join_order' },
              ],
            },
          }],
        })
      }
      return defaultFetch(input, options)
    })

    render(<ConversationWorkspace selectedConversationId={conversation.id} />)

    const configuration = within(await screen.findByLabelText('Configured model roles'))
    expect(configuration.getByText('qwen3:8b')).toBeTruthy()
    expect(configuration.getAllByText('qwen3:4b-instruct')).toHaveLength(2)
    expect(configuration.getAllByText('candidate · validation pending')).toHaveLength(3)
    expect(await screen.findByText('EDA completed. Mean 25.')).toBeTruthy()
    expect(screen.queryByLabelText('Workflow model roles')).toBeNull()
    expect(screen.queryByText('The workflow completed.')).toBeNull()
    expect(screen.getByText('I couldn’t complete that analysis in chat. Try asking for a dataset summary or a data quality check.')).toBeTruthy()
    expect(screen.queryByText(/No registered chat tool|private-task-id|This chat path cannot compute/)).toBeNull()
    expect(screen.getByText(/Specify the starting table and the matching columns/)).toBeTruthy()
    expect(screen.queryByText('Found 1 dataset file.')).toBeNull()
    expect(screen.queryByText('Partial result')).toBeNull()
  })

  it('creates a conversation, sends a message, and displays the persisted result', async () => {
    const onHistoryChanged = vi.fn()
    render(<ConversationWorkspace onHistoryChanged={onHistoryChanged} />)
    expect(await screen.findByText('Provider is not configured.')).toBeTruthy()
    expect(await screen.findByRole('heading', { name: "What can I help you with?" })).toBeTruthy()

    const input = screen.getByLabelText('Your message')
    fireEvent.change(input, { target: { value: 'Show my profile' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect(await screen.findByText('The stored profile is ready.')).toBeTruthy()
    expect(onHistoryChanged).toHaveBeenCalledOnce()
    expect(screen.queryByLabelText('Visualization Canvas')).toBeNull()
    expect(screen.getByText('Reviewing a data profile')).toBeTruthy()
    const sentRequest = globalThis.fetch.mock.calls.find(([url]) => (
      new URL(String(url), window.location.origin).pathname
      === `/api/v1/chat/conversations/${conversation.id}/messages`
    ))
    expect(JSON.parse(sentRequest[1].body)).toEqual({
      content: 'Show my profile',
      request_id: expect.stringMatching(/^[0-9a-f-]{36}$/),
    })
    expect(input.value).toBe('')
  })

  it('reuses the admitted submission identity after a transport failure and remount', async () => {
    const defaultFetch = globalThis.fetch.getMockImplementation()
    const submitted = []
    let failFirst = true
    globalThis.fetch.mockImplementation((input, options = {}) => {
      const { pathname } = new URL(String(input), window.location.origin)
      if (pathname === `/api/v1/chat/conversations/${conversation.id}/messages`) {
        submitted.push(JSON.parse(options.body))
        if (failFirst) {
          failFirst = false
          return Promise.reject(new Error('Connection interrupted'))
        }
      }
      return defaultFetch(input, options)
    })
    const first = render(<ConversationWorkspace initialConversationId={conversation.id} />)
    let input = await screen.findByLabelText('Your message')
    fireEvent.change(input, { target: { value: 'Show my profile' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
    await waitFor(() => expect(submitted).toHaveLength(1))
    await screen.findByText('Connection interrupted')
    first.unmount()
    render(<ConversationWorkspace initialConversationId={conversation.id} />)
    input = await screen.findByLabelText('Your message')
    fireEvent.change(input, { target: { value: 'Show my profile' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
    await screen.findByText('The stored profile is ready.')
    expect(submitted).toHaveLength(2)
    expect(submitted[1]).toEqual(submitted[0])
    expect(sessionStorage.getItem(`insightos-chat-submission:${conversation.id}`)).toBeNull()
  })

  it('opens the same workspace for a persisted dashboard and deduplicates replay', async () => {
    const defaultFetch = globalThis.fetch.getMockImplementation()
    let submissions = 0
    let revisionRequest
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const response = await defaultFetch(input, options)
      const { pathname } = new URL(String(input), window.location.origin)
      if (pathname !== `/api/v1/chat/conversations/${conversation.id}/messages`
        || options.method !== 'POST') return response
      submissions += 1
      const payload = JSON.parse(options.body)
      revisionRequest = payload.dashboard_revision ?? revisionRequest
      const turn = await response.json()
      turn.user_message.content = 'Build a dashboard'
      turn.assistant_message.content = 'Dashboard saved.'
      turn.assistant_message.metadata.structured_results = [{
        tool: 'automatic_dashboard', status: 'succeeded', summary: 'Saved dashboard',
        data: { dashboard_id: 'a'.repeat(32), dashboard_revision: revisionRequest ? 2 : 1,
          charts: [{ title: 'Sales', type: 'bar', data: [] }] },
      }]
      return jsonResponse(turn)
    })
    render(<ConversationWorkspace initialConversationId={conversation.id} />)
    const input = await screen.findByLabelText('Your message')
    for (let index = 0; index < 2; index += 1) {
      fireEvent.change(input, { target: { value: 'Build a dashboard' } })
      fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
      await waitFor(() => {
        expect(submissions).toBe(index + 1)
        expect(input.value).toBe('')
      })
    }
    expect(screen.getByLabelText('Visualization Canvas')).toBeTruthy()
    expect(screen.getAllByText('Dashboard saved.')).toHaveLength(1)
    fireEvent.click(screen.getByLabelText('Revise active dashboard'))
    fireEvent.change(input, { target: { value: 'Change the sales chart' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
    await waitFor(() => expect(revisionRequest).toEqual({
      dashboard_id: 'a'.repeat(32), expected_revision: 1,
    }))
  })

  it('loads a conversation selected from History', async () => {
    render(<ConversationWorkspace selectedConversationId={conversation.id} />)

    expect(await screen.findByRole('heading', { name: 'Summarize data' })).toBeTruthy()
    const request = globalThis.fetch.mock.calls.find(([url]) => (
      new URL(String(url), window.location.origin).pathname
      === `/api/v1/chat/conversations/${conversation.id}`
    ))
    expect(request).toBeTruthy()
  })

  it('hides internal workflow results and renders dashboard clarification', async () => {
    const defaultFetch = globalThis.fetch.getMockImplementation()
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (
        url.pathname === `/api/v1/chat/conversations/${conversation.id}`
        && options.method !== 'POST'
      ) {
        return jsonResponse({
          ...conversation,
          total_messages: 1,
          limit: 25,
          offset: 0,
          messages: [{
            id: 23,
            sequence: 2,
            role: 'assistant',
            content: 'The handoff was not dispatched.',
            metadata: {
              execution_status: 'partial',
              tool_activities: [],
              structured_results: [
                {
                  tool: 'specialist_handoff',
                  status: 'proposed',
                  summary: 'A runtime-owned specialist input contract was prepared.',
                  data: { execution_status: 'not_dispatched' },
                },
                {
                  tool: 'specialist_handoff',
                  status: 'blocked',
                  summary: 'No verified profile was available.',
                  data: { reason: 'Missing trusted profile state.' },
                },
                {
                  tool: 'orchestrator_contract_repair',
                  status: 'succeeded',
                  summary: 'The response was repaired before dispatch.',
                  data: { repair_attempts: 1 },
                },
                {
                  type: 'pending_clarification',
                  status: 'pending',
                  workflow_id: 'dashboard-workflow',
                  questions: ['Which column should measure student performance?'],
                },
                { status: 'pending', summary: 'An older unlabelled result.' },
                null,
              ],
              warnings: [],
            },
            created_at: '2026-10-19T10:01:01',
          }],
        })
      }
      return defaultFetch(input, options)
    })

    render(<ConversationWorkspace selectedConversationId={conversation.id} />)

    expect(await screen.findByText('I need one more detail before I can continue.')).toBeTruthy()
    expect(screen.queryByText('Specialist handoff prepared — not dispatched')).toBeNull()
    expect(screen.queryByText('Specialist handoff blocked')).toBeNull()
    expect(screen.queryByText('Orchestrator response repaired before dispatch')).toBeNull()
    expect(screen.queryByText('Show technical details')).toBeNull()
    expect(screen.getByText('Clarification needed')).toBeTruthy()
    expect(screen.getByText('Which column should measure student performance?')).toBeTruthy()
    expect(screen.getByText('Assistant result')).toBeTruthy()
    expect(screen.getByLabelText('Your message')).toBeTruthy()
  })

  it('creates a dashboard and saves a completed Assistant report by reference', async () => {
    const dashboard = {
      id: 'a'.repeat(32),
      title: 'Pinned Assistant report',
      definition: {
        analysis_request: null,
        chart_requests: [],
        layout: [],
        forecast_components: [],
        analytics_components: [],
      },
    }
    const workflowId = 'b'.repeat(32)
    const taskId = 'tool:generate_evidence_report:verified-report'
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations' && options.method === 'POST') {
        return jsonResponse(conversation, 201)
      }
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({
          provider: 'none',
          status: 'not_configured',
          message: 'Provider is not configured.',
        })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === `/api/v1/chat/conversations/${conversation.id}/messages`) {
        return jsonResponse({
          conversation,
          user_message: {
            id: 22,
            sequence: 1,
            role: 'user',
            content: 'Save the report',
            created_at: '2026-10-19T10:01:00',
          },
          assistant_message: {
            id: 23,
            sequence: 2,
            role: 'assistant',
            content: 'The verified report is ready.',
            metadata: {
              execution_status: 'completed',
              tool_activities: [],
              structured_results: [{
                tool: 'generate_evidence_report',
                status: 'succeeded',
                summary: 'Generated a verified report.',
                data: { findings: [] },
                references: [{
                  type: 'analytics_workflow_result',
                  workflow_id: workflowId,
                  task_id: taskId,
                }],
              }],
              warnings: [],
            },
            created_at: '2026-10-19T10:01:01',
          },
          execution_status: 'completed',
          tool_activities: [],
          structured_results: [],
          warnings: [],
          error_code: null,
        })
      }
      if (url.pathname === '/api/v1/dashboards' && options.method === 'GET') {
        return jsonResponse([])
      }
      if (url.pathname === '/api/v1/dashboards' && options.method === 'POST') {
        expect(JSON.parse(options.body)).toMatchObject({
          title: 'Assistant evidence',
          analysis_request: null,
          chart_requests: [],
        })
        return jsonResponse(dashboard, 201)
      }
      if (
        url.pathname === `/api/v1/dashboards/${dashboard.id}/analytics-results`
        && options.method === 'POST'
      ) {
        expect(JSON.parse(options.body)).toEqual({
          workflow_id: workflowId,
          task_id: taskId,
        })
        return jsonResponse({
          dashboard,
          analytics_component: {},
          duplicate: false,
        })
      }
      return jsonResponse({ detail: `Unexpected request: ${url.pathname}` }, 500)
    })

    render(<ConversationWorkspace />)
    await screen.findByRole('heading', { name: "What can I help you with?" })
    const input = screen.getByLabelText('Your message')
    fireEvent.change(input, { target: { value: 'Save the report' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect(await screen.findByText('The verified report is ready.')).toBeTruthy()
    expect(screen.getByText('Analysis report')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Save verified report to dashboard' }))
    fireEvent.change(await screen.findByLabelText('Save this report to dashboard'), {
      target: { value: '__create_dashboard__' },
    })
    fireEvent.change(screen.getByLabelText('New dashboard name'), {
      target: { value: 'Assistant evidence' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Save verified report' }))

    expect(await screen.findByText(
      'Saved the verified analytics result to dashboard "Pinned Assistant report".',
    )).toBeTruthy()
    expect(globalThis.fetch).toHaveBeenCalledWith(
      expect.stringContaining(`/api/v1/dashboards/${dashboard.id}/analytics-results`),
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('discovers and runs a registered structured report, then offers dashboard save', async () => {
    const workflowId = 'c'.repeat(32)
    const taskId = 'tool:generate_evidence_report:structured'
    const dashboard = {
      id: 'd'.repeat(32),
      title: 'Structured analytics',
      definition: {
        analysis_request: null,
        chart_requests: [],
        layout: [],
        forecast_components: [],
        analytics_components: [],
      },
    }
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'none', status: 'not_configured', message: '' })
      }
      if (url.pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({
          operations: [{
            operation: 'generate_evidence_report',
            description: 'Compute deterministic grouped findings and charts.',
            source_scope: 'multiple_datasets',
            execution_kind: 'deterministic',
            supported_outputs: ['summary', 'findings', 'charts', 'provenance'],
            workflow_report_result: true,
            plan_eligible: true,
            dependency_ordering: true,
            supported_result_references: [],
            parameter_schema: {
              type: 'object',
              properties: { sources: { type: 'array' } },
              required: ['sources'],
            },
          }],
        })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/analytics/executions' && options.method === 'POST') {
        expect(JSON.parse(options.body)).toEqual({
          operation: 'generate_evidence_report',
          parameters: { sources: [] },
        })
        return jsonResponse({
          contract_version: 1,
          request_id: workflowId,
          execution_id: workflowId,
          workflow_id: workflowId,
          task_id: taskId,
          operation: 'generate_evidence_report',
          workflow_status: 'completed',
          task_status: 'completed',
          dependency_task_ids: [],
          source_references: [],
          parameters: { sources: [] },
          result_sha256: 'e'.repeat(64),
          result: {
            summary: { joined_row_count: 7, group_count: 1, findings_count: 1 },
            findings: [{ id: 'finding-1', statement: 'Revenue equals 42.' }],
            charts: [{
              title: 'Revenue by region',
              chart_type: 'bar',
              x_field: 'region',
              y_field: 'revenue',
              data: {
                labels: ['west'],
                series: [{ name: 'revenue', values: [42] }],
              },
              warnings: [],
            }],
            warnings: [],
          },
          evidence: [],
          warnings: [],
          provenance: { operation_id: 'f'.repeat(64) },
          completed_at: '2026-10-28T10:00:00+00:00',
        })
      }
      if (url.pathname === '/api/v1/dashboards' && options.method === 'GET') {
        return jsonResponse([dashboard])
      }
      if (
        url.pathname === `/api/v1/dashboards/${dashboard.id}/analytics-results`
        && options.method === 'POST'
      ) {
        return jsonResponse({
          dashboard,
          analytics_component: {},
          duplicate: false,
        })
      }
      return jsonResponse({ detail: `Unexpected request: ${url.pathname}` }, 500)
    })

    render(<ConversationWorkspace />)
    const operationSelect = await screen.findByLabelText('Evidence-report operation')
    expect(operationSelect.options[0].value).toBe('generate_evidence_report')
    fireEvent.change(screen.getByLabelText('Operation parameters as JSON'), {
      target: { value: '{"sources":[]}' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Run structured analytics' }))

    expect(await screen.findByText(/workflow completed · operation completed/)).toBeTruthy()
    expect(screen.getByText('Revenue equals 42.')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Revenue by region' })).toBeTruthy()
    expect(await screen.findByLabelText('Save this report to dashboard')).toBeTruthy()
    expect(screen.getByText(/Parameter schema/)).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Save verified report' }))
    expect(await screen.findByText(
      'Saved the verified analytics result to dashboard "Structured analytics".',
    )).toBeTruthy()
  })

  it('reports malformed structured parameters before sending an execution request', async () => {
    render(<ConversationWorkspace />)
    await screen.findByLabelText('Evidence-report operation')
    fireEvent.change(screen.getByLabelText('Operation parameters as JSON'), {
      target: { value: '{invalid' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Run structured analytics' }))

    expect(await screen.findByText('Operation parameters must be valid JSON.')).toBeTruthy()
    expect(globalThis.fetch).not.toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/chat/analytics/executions'),
      expect.anything(),
    )
  })

  it('validates a plan locally and presents successful and failed operations for saving', async () => {
    const planWorkflowId = 'c'.repeat(32)
    let planSubmissions = 0
    const planDashboard = {
      id: 'd'.repeat(32),
      title: 'Structured analytics',
      definition: {
        analysis_request: null,
        chart_requests: [],
        layout: [],
        forecast_components: [],
        analytics_components: [],
      },
    }
    const resultReference = {
      workflow_id: planWorkflowId,
      task_id: 'summary',
      result_sha256: 'd'.repeat(64),
    }
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'none', status: 'not_configured', message: '' })
      }
      if (url.pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({
          operations: [{
            operation: 'generate_evidence_report',
            description: 'Generate verified report output.',
            source_scope: 'multiple_datasets',
            execution_kind: 'deterministic',
            supported_outputs: ['summary', 'findings', 'charts', 'provenance'],
            workflow_report_result: true,
            plan_eligible: true,
            parameter_schema: { type: 'object', properties: {} },
          }],
          plan_limits: {
            maximum_operations: 5,
            maximum_dependency_depth: 4,
            supports_result_handoffs: false,
          },
        })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/analytics/plans' && options.method === 'POST') {
        planSubmissions += 1
        if (planSubmissions > 1) {
          return jsonResponse({ detail: 'Temporary plan error.' }, 503)
        }
        expect(JSON.parse(options.body)).toEqual({
          operations: [
            {
              operation_id: 'failed',
              operation: 'generate_evidence_report',
              parameters: { sources: [] },
              depends_on: [],
            },
            {
              operation_id: 'summary',
              operation: 'generate_evidence_report',
              parameters: { sources: [] },
              depends_on: [],
            },
            {
              operation_id: 'blocked',
              operation: 'generate_evidence_report',
              parameters: { sources: [] },
              depends_on: ['failed'],
            },
          ],
        })
        return jsonResponse({
          plan_id: planWorkflowId,
          workflow_id: planWorkflowId,
          status: 'partial',
          operations: [
            {
              operation_id: 'failed',
              operation: 'generate_evidence_report',
              status: 'failed',
              depends_on: [],
              result_reference: null,
              result: null,
              source_references: [],
              provenance: null,
              warnings: [],
              error_code: 'synthetic_failure',
              reason: 'Operation failed.',
            },
            {
              operation_id: 'blocked',
              operation: 'generate_evidence_report',
              status: 'blocked',
              depends_on: ['failed'],
              result_reference: null,
              result: null,
              source_references: [],
              provenance: null,
              warnings: [],
              error_code: 'dependency_not_completed',
              reason: null,
            },
            {
              operation_id: 'summary',
              operation: 'generate_evidence_report',
              status: 'completed',
              depends_on: [],
              result_reference: resultReference,
              result: {
                summary: { joined_row_count: 7 },
                findings: [{ id: 'finding-1', statement: 'Seven rows were joined.' }],
                charts: [],
                warnings: [],
              },
              source_references: [],
              provenance: { operation_id: 'e'.repeat(64) },
              warnings: [],
              error_code: null,
              reason: null,
            },
          ],
        })
      }
      if (url.pathname === '/api/v1/dashboards' && options.method === 'GET') {
        return jsonResponse([planDashboard])
      }
      if (
        url.pathname === `/api/v1/dashboards/${planDashboard.id}/analytics-results`
        && options.method === 'POST'
      ) {
        expect(JSON.parse(options.body)).toEqual({
          workflow_id: planWorkflowId,
          task_id: 'summary',
        })
        return jsonResponse({ dashboard: planDashboard, analytics_component: {}, duplicate: false })
      }
      return jsonResponse({ detail: `Unexpected request: ${url.pathname}` }, 500)
    })

    render(<ConversationWorkspace />)
    const planInput = await screen.findByLabelText('Analytics plan as JSON')
    fireEvent.change(planInput, {
      target: {
        value: JSON.stringify({
          operations: [
            {
              operation_id: 'failed',
              operation: 'generate_evidence_report',
              parameters: { sources: [] },
              depends_on: [],
            },
            {
              operation_id: 'summary',
              operation: 'generate_evidence_report',
              parameters: { sources: [] },
              depends_on: [],
            },
            {
              operation_id: 'blocked',
              operation: 'generate_evidence_report',
              parameters: { sources: [] },
              depends_on: ['failed'],
            },
          ],
        }),
      },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Validate and run plan' }))

    expect(await screen.findByText(/Plan .* · partial/)).toBeTruthy()
    expect(screen.getByLabelText('Operation failed: failed')).toBeTruthy()
    expect(screen.getByLabelText('Operation blocked: blocked')).toBeTruthy()
    expect(screen.getByText('Seven rows were joined.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Validate and run plan' }))
    expect(await screen.findByText('Temporary plan error.')).toBeTruthy()
    expect(screen.getByText('Seven rows were joined.')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Save verified result to dashboard' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Save verified report' }))
    expect(await screen.findByText(
      'Saved the verified analytics result to dashboard "Structured analytics".',
    )).toBeTruthy()
  })

  it('rejects invalid plan dependencies without sending an execution request', async () => {
    render(<ConversationWorkspace />)
    fireEvent.change(await screen.findByLabelText('Analytics plan as JSON'), {
      target: {
        value: JSON.stringify({
          operations: [
            {
              operation_id: 'same',
              operation: 'generate_evidence_report',
              parameters: {},
              depends_on: ['same'],
            },
          ],
        }),
      },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Validate and run plan' }))
    expect(await screen.findByText('Operation "same" cannot depend on itself.')).toBeTruthy()
    expect(globalThis.fetch).not.toHaveBeenCalledWith(
      expect.stringContaining('/api/v1/chat/analytics/plans'),
      expect.anything(),
    )
  })

  it('preserves the draft and reports an API error', async () => {
    render(<ConversationWorkspace />)
    await screen.findByRole('heading', { name: "What can I help you with?" })
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === `/api/v1/chat/conversations/${conversation.id}/messages`) {
        return jsonResponse({ detail: 'A response is already being generated.' }, 409)
      }
      if (url.pathname === '/api/v1/chat/conversations' && options.method === 'POST') {
        return jsonResponse(conversation, 201)
      }
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'none', status: 'not_configured', message: '' })
      }
      if (url.pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({ operations: [] })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === `/api/v1/chat/conversations/${conversation.id}`) {
        return jsonResponse({ ...conversation, total_messages: 0, messages: [], offset: 0 })
      }
      return jsonResponse({ detail: 'Unexpected request.' }, 500)
    })

    const input = screen.getByLabelText('Your message')
    fireEvent.change(input, { target: { value: 'Keep this draft' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect((await screen.findByRole('alert')).textContent).toContain('A response is already being generated.')
    await waitFor(() => expect(input.value).toBe('Keep this draft'))
  })

  it('shows model failures as errors and allows another message to recover', async () => {
    let requestCount = 0
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations' && options.method === 'POST') {
        return jsonResponse(conversation, 201)
      }
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'ollama', status: 'healthy', message: '' })
      }
      if (url.pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({ operations: [] })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === `/api/v1/chat/conversations/${conversation.id}`) {
        return jsonResponse({ ...conversation, total_messages: 0, messages: [], offset: 0 })
      }
      if (url.pathname === `/api/v1/chat/conversations/${conversation.id}/messages`) {
        requestCount += 1
        const failed = requestCount === 1
        return jsonResponse({
          conversation: { ...conversation, status: 'Active' },
          user_message: {
            id: 30 + requestCount * 2,
            sequence: requestCount * 2 - 1,
            role: 'user',
            content: JSON.parse(options.body).content,
            created_at: '2026-10-19T10:01:00',
          },
          assistant_message: {
            id: 31 + requestCount * 2,
            sequence: requestCount * 2,
            role: 'assistant',
            content: failed
              ? 'The configured model returned an empty response. Retry, and check the local model if this continues.'
              : '20',
            metadata: {
              execution_status: failed ? 'failed' : 'completed',
              tool_activities: [],
              structured_results: [],
              warnings: [],
            },
            created_at: '2026-10-19T10:01:01',
          },
          execution_status: failed ? 'failed' : 'completed',
          tool_activities: [],
          structured_results: [],
          warnings: [],
          error_code: failed ? 'provider_response_invalid' : null,
        })
      }
      return jsonResponse({ detail: `Unexpected request: ${url.pathname}` }, 500)
    })

    render(<ConversationWorkspace />)
    await screen.findByRole('heading', { name: "What can I help you with?" })

    const input = screen.getByLabelText('Your message')
    fireEvent.change(input, { target: { value: '10+10' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    const failure = await screen.findByRole('alert')
    expect(failure.textContent).toBe('I couldn’t complete this request. Please try again.')
    expect(input.value).toBe('')
    expect(screen.getByRole('button', { name: 'Send message' }).disabled).toBe(true)

    fireEvent.change(input, { target: { value: 'Try again: 10+10' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect(await screen.findByText('20')).toBeTruthy()
    expect(screen.getAllByRole('alert')).toHaveLength(1)
    expect(requestCount).toBe(2)
  })

  it('uses the existing project and dataset APIs for optional conversation context', async () => {
    const createPayloads = []
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations' && options.method === 'POST') {
        createPayloads.push(JSON.parse(options.body))
        return jsonResponse({
          ...conversation,
          project_id: 31,
          dataset_id: 42,
        }, 201)
      }
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'none', status: 'not_configured', message: '' })
      }
      if (url.pathname === '/api/v1/projects') {
        return jsonResponse([{ id: 31, name: 'Existing project' }])
      }
      if (url.pathname === '/api/v1/projects/31/datasets') {
        return jsonResponse([{ id: 42, name: 'Existing dataset', project_id: 31 }])
      }
      return jsonResponse({ detail: 'Unexpected request.' }, 500)
    })

    render(<ConversationWorkspace />)
    fireEvent.click(screen.getByRole('button', { name: 'Add data' }))
    fireEvent.click(screen.getByRole('button', { name: /Existing dataset/ }))
    fireEvent.change(await screen.findByLabelText(/Project context/), {
      target: { value: '31' },
    })
    fireEvent.change(await screen.findByLabelText(/Dataset context/), {
      target: { value: '42' },
    })
    expect(screen.getByRole('button', { name: 'What patterns or outliers stand out?' })).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'What is data, in simple terms?' })).toBeNull()
    fireEvent.change(screen.getByLabelText('Your message'), {
      target: { value: 'Summarize this dataset' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    await waitFor(() => expect(createPayloads).toEqual([{
      project_id: 31,
      dataset_id: 42,
    }]))
  })
it('displays human-readable error when analytics capabilities return 404', async () => {
    globalThis.fetch.mockImplementation(async (input) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'none', status: 'not_configured', message: '' })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({ detail: 'Not Found' }, 404)
      }
      return jsonResponse({ detail: 'Unexpected request.' }, 500)
    })

    render(<ConversationWorkspace />)
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toContain('Analytics capabilities endpoint not found')
  })

  it('displays human-readable error when analytics capabilities return 409 profile required', async () => {
    globalThis.fetch.mockImplementation(async (input) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'none', status: 'not_configured', message: '' })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({
          detail: {
            code: 'workspace_profile_required',
            message: 'Create a local workspace profile before using protected workspace data.',
          },
        }, 409)
      }
      return jsonResponse({ detail: 'Unexpected request.' }, 500)
    })

    render(<ConversationWorkspace />)
    expect(await screen.findByRole('alert')).toBeTruthy()
    expect(screen.getByRole('alert').textContent).toContain('No workspace profile found')
  })

  it('shows general example questions before data is attached and fills the draft on click', async () => {
    globalThis.fetch.mockImplementation(async (input) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === '/api/v1/chat/conversations') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/provider-status') {
        return jsonResponse({ provider: 'none', status: 'not_configured', message: '' })
      }
      if (url.pathname === '/api/v1/projects') return jsonResponse([])
      if (url.pathname === '/api/v1/chat/analytics/capabilities') {
        return jsonResponse({ operations: [] })
      }
      return jsonResponse({ detail: 'Unexpected request.' }, 500)
    })

    render(<ConversationWorkspace />)
    expect(await screen.findByRole('heading', { name: "What can I help you with?" })).toBeTruthy()
    expect(screen.queryByLabelText('Saved conversations')).toBeNull()
    expect(globalThis.fetch.mock.calls.some(([input, options]) => (
      new URL(String(input), window.location.origin).pathname === '/api/v1/chat/conversations'
      && options?.method !== 'POST'
    ))).toBe(false)
    expect(screen.queryByRole('button', { name: 'Which products generate the most revenue?' })).toBeNull()
    const chip = screen.getByRole('button', { name: 'What is data, in simple terms?' })
    expect(chip).toBeTruthy()
    fireEvent.click(chip)

    const textarea = screen.getByLabelText('Your message')
    expect(textarea.value).toBe('What is data, in simple terms?')
  })

  it('switches to visualization mode only when the persisted assistant result contains a chart', async () => {
    const defaultFetch = globalThis.fetch.getMockImplementation()
    globalThis.fetch.mockImplementation(async (input, options = {}) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname === `/api/v1/chat/conversations/${conversation.id}/messages`) {
        return jsonResponse({
          conversation,
          user_message: {
            id: 32,
            sequence: 1,
            role: 'user',
            content: 'I need help understanding this.',
            created_at: '2026-10-19T10:01:00',
          },
          assistant_message: {
            id: 33,
            sequence: 2,
            role: 'assistant',
            content: 'Here is the persisted result.',
            metadata: {
              execution_status: 'completed',
              tool_activities: [],
              structured_results: [{
                tool: 'generate_evidence_report',
                status: 'succeeded',
                summary: 'Monthly revenue',
                data: {
                  charts: [{
                    title: 'Monthly revenue',
                    chart_type: 'bar',
                    x_field: 'month',
                    y_field: 'revenue',
                    data: {
                      labels: ['Jan'],
                      series: [{ name: 'Revenue', values: [12] }],
                    },
                  }],
                  layout: [{
                    chart_index: 0,
                    x: 0,
                    y: 0,
                    width: 12,
                    height: 6,
                  }],
                  findings: [],
                },
                references: [],
              }],
              warnings: [],
            },
            created_at: '2026-10-19T10:01:01',
          },
          execution_status: 'completed',
          tool_activities: [],
          structured_results: [],
          warnings: [],
          error_code: null,
        })
      }
      return defaultFetch(input, options)
    })

    render(<ConversationWorkspace />)
    fireEvent.change(await screen.findByLabelText('Your message'), {
      target: { value: 'I need help understanding this.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))

    expect(await screen.findByLabelText('Visualization Canvas')).toBeTruthy()
    expect(screen.getAllByRole('heading', { name: 'Monthly revenue' }).length).toBeGreaterThan(0)
    expect(screen.getByLabelText('Dashboard charts').querySelector('.dashboard-chart-placement').style.gridColumn)
      .toBe('1 / span 12')
    const workspace = screen.getByLabelText('InsightOS assistant')
    fireEvent.change(screen.getByLabelText('Your message'), { target: { value: 'Unsaved follow-up' } })
    fireEvent.click(screen.getByRole('button', { name: 'Close Assistant' }))
    expect(workspace.dataset.assistantHidden).toBe('true')
    expect(screen.queryByRole('button', { name: 'Send message' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Close Data Explorer' }))
    expect(workspace.dataset.dataHidden).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'Open Data Explorer' }))
    expect(workspace.dataset.dataHidden).toBe('false')
    fireEvent.click(screen.getByRole('button', { name: 'Open Assistant' }))
    expect(workspace.dataset.assistantHidden).toBe('false')
    expect(screen.getByLabelText('Your message').value).toBe('Unsaved follow-up')
    fireEvent.click(screen.getByRole('button', { name: 'Close workspace' }))
    expect(screen.queryByLabelText('Visualization Canvas')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Open workspace' }))
    expect(screen.getByLabelText('Visualization Canvas')).toBeTruthy()
    expect(screen.getAllByRole('heading', { name: 'Monthly revenue' }).length).toBeGreaterThan(0)
  })

  it('starts a fresh conversation when requested from the application sidebar', async () => {
    const workspace = render(
      <ConversationWorkspace selectedConversationId={conversation.id} newConversationRequest={0} />,
    )
    expect(await screen.findByRole('heading', { name: 'Summarize data' })).toBeTruthy()

    workspace.rerender(<ConversationWorkspace newConversationRequest={1} />)

    expect(await screen.findByRole('heading', { name: 'What can I help you with?' })).toBeTruthy()
  })

  it('renders cleaning comparison missing values, numeric summaries, and unavailable states', async () => {
    globalThis.fetch = vi.fn(async (input) => {
      const url = new URL(String(input), window.location.origin)
      if (url.pathname.endsWith('/comparison')) {
        return jsonResponse({
          original: {
            row_count: 0,
            column_count: 2,
            duplicate_row_count: 0,
            numeric: {
              amount: { status: 'unavailable', valid_count: 0 },
              mixed: { status: 'available', valid_count: 2, min: 1, max: 3, mean: 2, median: 2 },
            },
          },
          cleaned: {
            row_count: 0,
            column_count: 2,
            duplicate_row_count: 0,
            numeric: {
              amount: { status: 'unavailable', valid_count: 0 },
              mixed: { status: 'available', valid_count: 2, min: 1, max: 2, mean: 1.5, median: 1.5 },
            },
          },
          differences: {
            columns_removed: [],
            columns_added: [],
            missing_value_changes: {
              amount: { before: 0, after: 0 },
              status: { before: 2, after: 1 },
            },
            type_changes: [],
          },
          operations: [{ operation_id: 'da.missing_value_handling' }],
        })
      }
      return jsonResponse({}, 404)
    })

    render(<CleaningArtifactCard artifact={{
      dataset_id: 7,
      file_id: 11,
      execution_id: 21,
      cleaned_file_id: 12,
      table_name: 'Cleaned dataset',
      rows: 0,
      csv_available: false,
    }} />)

    fireEvent.click(screen.getByRole('button', { name: 'Compare with original' }))
    expect(await screen.findByText(/Missing values:/)).toBeTruthy()
    expect(screen.getByText(/status: 2 → 1/)).toBeTruthy()
    expect(screen.getByText(/amount: unavailable/)).toBeTruthy()
    expect(screen.getByText(/mixed: min 1 → 1/)).toBeTruthy()
  })

  it('renders cleaning comparison errors', async () => {
    globalThis.fetch = vi.fn(async () =>
      new Response(JSON.stringify({ detail: { message: 'Cleaning provenance is unavailable.' } }), {
        status: 409,
        headers: { 'Content-Type': 'application/json' },
      })
    )
    render(<CleaningArtifactCard artifact={{
      dataset_id: 7,
      file_id: 11,
      execution_id: 21,
      cleaned_file_id: 12,
      table_name: 'Cleaned dataset',
      rows: 2,
      csv_available: false,
    }} />)
    fireEvent.click(screen.getByRole('button', { name: 'Compare with original' }))
    expect(await screen.findByText('Cleaning provenance is unavailable.')).toBeTruthy()
  })
})
