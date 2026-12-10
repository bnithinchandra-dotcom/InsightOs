import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import App from './App'
import { salesPresentationKey } from './salesDashboardPresentation'

vi.mock('./BrowserExecution', () => ({ default: () => <div data-testid="browser-execution" /> }))
vi.mock('./ConversationWorkspace', async () => {
  const React = await import('react')
  let mountCount = 0
  return {
    default: function ConversationWorkspaceMock({
      selectedConversationId,
      newConversationRequest,
      active,
    }) {
      const [mountId] = React.useState(() => ++mountCount)
      return (
        <div data-testid="page-assistant" data-instance={mountId} data-active={active}>
          <span data-testid="new-conversation-request">{newConversationRequest}</span>
          Assistant {selectedConversationId}
        </div>
      )
    },
  }
})
vi.mock('./DataWorkspace', () => ({
  default: ({ page, initialProjectId, initialDatasetId }) => (
    <div
      data-testid={`page-${page}`}
      data-project-id={initialProjectId}
      data-dataset-id={initialDatasetId}
    >
      Data {page}
    </div>
  ),
}))
vi.mock('./Dashboards', () => ({ default: () => <div data-testid="page-dashboards">Dashboards</div> }))
vi.mock('./Overview', () => ({ default: () => <div data-testid="page-overview">Overview</div> }))
vi.mock('./ProjectWorkspace', () => ({
  default: ({ projectId, conversationId }) => (
    <div data-testid="page-project-workspace">
      Project {projectId}, conversation {conversationId}
    </div>
  ),
}))
vi.mock('./SchemaArchitect', () => ({ default: () => <div data-testid="page-schema">Schema Architect</div> }))
vi.mock('./WorkspacePages', () => ({
  HistoryPage: ({ onSelectConversation, onOpenProjectWorkspace }) => (
    <div data-testid="page-history">
      <button type="button" onClick={() => onSelectConversation?.(8)}>Previous conversation</button>
      <button
        type="button"
        onClick={() => onOpenProjectWorkspace?.({ id: 9, project_id: 31 })}
      >
        Project conversation
      </button>
    </div>
  ),
  ModelsAgentsPage: () => <div data-testid="page-models">Models</div>,
}))

function jsonResponse(body) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('application shell', () => {
  beforeEach(() => {
    localStorage.clear()
    window.location.hash = ''
    window.matchMedia = vi.fn(() => ({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
    globalThis.fetch = vi.fn(async (input) => {
      const path = new URL(String(input), window.location.origin).pathname
      if (path === '/health') return jsonResponse({ status: 'healthy' })
      if (path === '/api/v1/system/info') {
        return jsonResponse({ services: {}, application: { name: 'InsightOS' } })
      }
      return jsonResponse({ detail: `Unexpected request: ${path}` })
    })
  })

  afterEach(() => cleanup())

  it('opens the assistant by default and exposes only the two primary destinations', () => {
    render(<App />)
    expect(screen.getByTestId('page-assistant')).toBeTruthy()
    const navigation = screen.getByRole('navigation', { name: 'Main navigation' })
    for (const label of ['Datasets', 'Dashboards']) {
      expect(navigation.textContent).toContain(label)
    }
    expect(navigation.textContent).not.toContain('Assistant')
    expect(navigation.textContent).not.toContain('Settings')
    expect(navigation.textContent).not.toContain('Schema Architect')
    expect(screen.getByText('Settings')).toBeTruthy()
  })

  it('keeps Schema Architect accessible as an advanced Settings tool', () => {
    window.location.hash = '#settings'
    render(<App />)
    expect(screen.getByRole('link', { name: /Open Schema Architect/ }).getAttribute('href')).toBe('#analysis')
  })

  it('preserves legacy hash routes for chat, data, projects, schema and dashboards', () => {
    const cases = [
      ['#chat', 'page-assistant'],
      ['#datasets', 'page-datasets'],
      ['#projects', 'page-projects'],
      ['#analysis', 'page-schema'],
      ['#dashboards', 'page-dashboards'],
      ['#history', 'page-assistant'],
      ['#models', 'page-models'],
    ]

    for (const [hash, testId] of cases) {
      cleanup()
      window.location.hash = hash
      render(<App />)
      expect(screen.getByTestId(testId)).toBeTruthy()
    }
  })

  it('keeps the same assistant instance mounted while switching destinations', async () => {
    render(<App />)
    const assistant = screen.getByTestId('page-assistant')
    const instance = assistant.getAttribute('data-instance')

    window.location.hash = '#datasets'
    await waitFor(() => expect(screen.getByTestId('page-datasets')).toBeTruthy())
    expect(screen.getByTestId('page-assistant').getAttribute('data-instance')).toBe(instance)
    expect(screen.getByTestId('page-assistant').getAttribute('data-active')).toBe('false')

    window.location.hash = '#chat'
    await waitFor(() => expect(screen.getByTestId('page-assistant').getAttribute('data-active')).toBe('true'))
    expect(screen.getByTestId('page-assistant').getAttribute('data-instance')).toBe(instance)
  })

  it('restores the edited Sales Dashboard pie after navigating away and back', async () => {
    window.location.hash = '#sales-dashboard'
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Design dashboard' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Dashboard design prompt' }), {
      target: { value: 'Change Sales mix by category to a pie chart.' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'Apply prompt' }))
    await screen.findByText('Changed "Sales mix by category" to a pie chart.')
    const pie = screen.getByRole('img', { name: /Pie chart of recorded sales by category/ })
    const saved = localStorage.getItem(salesPresentationKey())
    expect(JSON.parse(saved).chart_types).toEqual({ 'category-mix': 'pie' })

    window.location.hash = '#dashboards'
    await screen.findByTestId('page-dashboards')
    expect(pie.isConnected).toBe(false)
    window.location.hash = '#sales-dashboard'
    const restored = await screen.findByRole('img', { name: /Pie chart of recorded sales by category/ })
    expect(restored.outerHTML).toBe(pie.outerHTML)
    expect(localStorage.getItem(salesPresentationKey())).toBe(saved)
  })

  it('keeps the history toggle available on the legacy route', () => {
    window.location.hash = '#history'
    render(<App />)
    expect(screen.getByTestId('page-assistant')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'History' })).toBeTruthy()
  })

  it('opens and closes history in the sidebar without navigating the page', () => {
    render(<App />)
    const historyToggle = screen.getByRole('button', { name: 'History' })
    const originalHash = window.location.hash

    expect(historyToggle.getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(historyToggle)
    expect(historyToggle.getAttribute('aria-expanded')).toBe('true')
    expect(screen.getByTestId('page-history')).toBeTruthy()
    expect(window.location.hash).toBe(originalHash)

    fireEvent.click(historyToggle)
    expect(historyToggle.getAttribute('aria-expanded')).toBe('false')
    expect(screen.queryByTestId('page-history')).toBeNull()
    expect(window.location.hash).toBe(originalHash)
  })

  it('selects a conversation from the sidebar history', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'History' }))
    fireEvent.click(screen.getByRole('button', { name: 'Previous conversation' }))

    await waitFor(() => expect(window.location.hash).toBe('#chat'))
    expect(screen.getByTestId('page-assistant').textContent).toContain('Assistant 8')
    expect(screen.queryByTestId('page-history')).toBeNull()
  })

  it('opens project-linked history in its dedicated workspace', async () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'History' }))
    fireEvent.click(screen.getByRole('button', { name: 'Project conversation' }))

    await waitFor(() => expect(window.location.hash).toBe('#project-workspace?projectId=31&conversationId=9'))
    expect(screen.getByTestId('page-project-workspace').textContent).toContain('Project 31, conversation 9')
    expect(screen.queryByTestId('page-history')).toBeNull()
  })

  it('passes project and dataset query selections to the data workspace', () => {
    window.location.hash = '#datasets?projectId=31&datasetId=42'
    render(<App />)

    expect(screen.getByTestId('page-datasets').getAttribute('data-project-id')).toBe('31')
    expect(screen.getByTestId('page-datasets').getAttribute('data-dataset-id')).toBe('42')
  })

  it('starts a new conversation from the sidebar and returns to chat', async () => {
    window.location.hash = '#datasets'
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'New conversation' }))

    await waitFor(() => expect(window.location.hash).toBe('#chat'))
    expect(screen.getByTestId('new-conversation-request').textContent).toBe('1')
  })

  it('collapses and expands the desktop navigation', () => {
    render(<App />)
    fireEvent.click(screen.getByRole('button', { name: 'Expand navigation' }))
    const collapse = screen.getByRole('button', { name: 'Collapse navigation' })
    fireEvent.click(collapse)
    expect(screen.getByRole('button', { name: 'Expand navigation' }).getAttribute('aria-expanded')).toBe('false')
    fireEvent.click(screen.getByRole('button', { name: 'Expand navigation' }))
    expect(screen.getByRole('button', { name: 'Collapse navigation' }).getAttribute('aria-expanded')).toBe('true')
  })

  it('applies and remembers an explicit theme choice', async () => {
    window.location.hash = '#settings'
    render(<App />)
    fireEvent.click(screen.getByRole('radio', { name: 'Dark' }))
    await waitFor(() => {
      expect(document.documentElement.dataset.theme).toBe('dark')
      expect(localStorage.getItem('insightos-theme')).toBe('dark')
    })
  })

  it('uses the system theme when no explicit preference is saved', async () => {
    window.matchMedia.mockReturnValue({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    })
    render(<App />)
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('dark'))
    expect(localStorage.getItem('insightos-theme')).toBeNull()
  })
})
