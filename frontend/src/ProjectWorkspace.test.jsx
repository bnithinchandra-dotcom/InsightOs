import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { getConversation, getProjectDatasets, getProjects } from './api'
import ProjectWorkspace from './ProjectWorkspace'

vi.mock('./api', () => ({
  getConversation: vi.fn(),
  getProjectDatasets: vi.fn(),
  getProjects: vi.fn(),
}))

vi.mock('./ConversationWorkspace', () => ({
  default: ({ selectedConversationId, active }) => (
    <div data-testid="project-conversation" data-active={String(active)}>
      Conversation {selectedConversationId}
    </div>
  ),
}))

describe('ProjectWorkspace', () => {
  beforeEach(() => {
    getProjects.mockResolvedValue([{ id: 31, name: 'Northwind project' }])
    getProjectDatasets.mockResolvedValue([{ id: 42, name: 'Sales data' }])
    getConversation.mockResolvedValue({
      id: 9,
      title: 'Quarterly review',
      project_id: 31,
    })
  })

  afterEach(() => cleanup())

  it('loads the authorized project and embeds its selected conversation', async () => {
    render(<ProjectWorkspace projectId="31" conversationId="9" />)

    expect(await screen.findByRole('heading', { name: 'Northwind project' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Conversation' })).toBeTruthy()
    expect(screen.getByTestId('project-conversation').textContent).toBe('Conversation 9')
    expect(screen.getByRole('link', { name: 'Open dataset' }).getAttribute('href'))
      .toBe('#datasets?projectId=31&datasetId=42')
    expect(getProjects).toHaveBeenCalled()
    expect(getProjectDatasets).toHaveBeenCalledWith('31', expect.any(AbortSignal))
    expect(getConversation).toHaveBeenCalledWith('9', {
      limit: 1,
      signal: expect.any(AbortSignal),
    })
  })

  it('rejects a conversation that belongs to a different project', async () => {
    getConversation.mockResolvedValue({
      id: 9,
      title: 'Other project conversation',
      project_id: 32,
    })
    render(<ProjectWorkspace projectId="31" conversationId="9" />)

    expect((await screen.findByRole('alert')).textContent)
      .toBe('This conversation does not belong to the selected project.')
    expect(screen.queryByTestId('project-conversation')).toBeNull()
  })

  it('rejects invalid route identifiers before requesting project data', async () => {
    render(<ProjectWorkspace projectId="../31" conversationId="9" />)

    expect((await screen.findByRole('alert')).textContent)
      .toBe('Open this workspace from a project-linked history item.')
    expect(getProjects).not.toHaveBeenCalled()
    expect(getProjectDatasets).not.toHaveBeenCalled()
    expect(getConversation).not.toHaveBeenCalled()
  })
})
