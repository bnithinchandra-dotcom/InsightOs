import { useEffect, useState } from 'react'
import { getConversation, getProjectDatasets, getProjects } from './api'
import ConversationWorkspace from './ConversationWorkspace'

function requestErrorMessage(error) {
  return error instanceof Error ? error.message : 'The project workspace could not be loaded.'
}

export default function ProjectWorkspace({ projectId, conversationId }) {
  const [result, setResult] = useState(null)

  useEffect(() => {
    const projectKey = String(projectId ?? '')
    const conversationKey = String(conversationId ?? '')
    if (!/^[1-9]\d*$/.test(projectKey) || !/^[1-9]\d*$/.test(conversationKey)) {
      return undefined
    }

    const controller = new AbortController()
    const key = `${projectKey}/${conversationKey}`
    Promise.all([
      getProjects(controller.signal),
      getProjectDatasets(projectKey, controller.signal),
      getConversation(conversationKey, { limit: 1, signal: controller.signal }),
    ])
      .then(([projects, datasets, conversation]) => {
        const project = projects.find((item) => String(item.id) === projectKey)
        if (!project) throw new Error('This project is unavailable or you do not have access.')
        if (String(conversation.project_id ?? '') !== projectKey) {
          throw new Error('This conversation does not belong to the selected project.')
        }
        setResult({ key, workspace: { project, datasets, conversation }, error: '' })
      })
      .catch((requestError) => {
        if (requestError.name !== 'AbortError') {
          setResult({ key, workspace: null, error: requestErrorMessage(requestError) })
        }
      })

    return () => controller.abort()
  }, [projectId, conversationId])

  const projectKey = String(projectId ?? '')
  const conversationKey = String(conversationId ?? '')
  const validIdentifiers = /^[1-9]\d*$/.test(projectKey) && /^[1-9]\d*$/.test(conversationKey)
  const key = `${projectKey}/${conversationKey}`
  const currentResult = result?.key === key ? result : null

  if (!validIdentifiers) {
    return (
      <section className="panel project-workspace-state" role="alert">
        Open this workspace from a project-linked history item.
      </section>
    )
  }
  if (!currentResult) {
    return <section className="panel project-workspace-state" role="status">Loading project workspace…</section>
  }
  if (currentResult.error) {
    return <section className="panel project-workspace-state" role="alert">{currentResult.error}</section>
  }
  if (!currentResult.workspace) return null

  const { workspace } = currentResult
  const { project, datasets, conversation } = workspace
  return (
    <div className="project-workspace">
      <section className="panel project-workspace-overview" aria-label="Project overview">
        <div className="project-workspace-heading">
          <div>
            <p className="eyebrow">Project workspace</p>
            <h2>{project.name}</h2>
            <p className="muted">
              {datasets.length} dataset{datasets.length === 1 ? '' : 's'} ·
              {' '}{conversation.title}
            </p>
          </div>
          <nav aria-label="Project workspace navigation">
            <a className="button button-secondary" href="#history">History</a>
            <a
              className="button button-secondary"
              href={`#datasets?projectId=${encodeURIComponent(project.id)}`}
            >
              Open project data
            </a>
          </nav>
        </div>
        <section className="project-workspace-datasets" aria-label="Project datasets">
          <h3>Project datasets</h3>
          {datasets.length ? (
            <ul className="project-dataset-list">
              {datasets.map((dataset) => (
                <li key={dataset.id}>
                  <span>{dataset.name}</span>
                  <a
                    className="text-link"
                    href={`#datasets?projectId=${encodeURIComponent(project.id)}&datasetId=${encodeURIComponent(dataset.id)}`}
                  >
                    Open dataset
                  </a>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">This project has no datasets yet.</p>
          )}
        </section>
      </section>
      <section className="project-workspace-conversation" aria-label="Project conversation">
        <h2>Conversation</h2>
        <ConversationWorkspace selectedConversationId={conversation.id} active />
      </section>
    </div>
  )
}
