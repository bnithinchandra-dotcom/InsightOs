import { useEffect, useId, useRef, useState } from 'react'
import { createConversation, getDatasetFile, sendDashboardMessage } from './api'
import { parseSalesDesignPrompt } from './dashboardDesign'
import { fileTables } from './datasetTables'
import './DashboardWorkspace.css'

const colors = {
  black: '#000000',
  white: '#ffffff',
  gray: '#a3a3a3',
  grey: '#a3a3a3',
  blue: '#2563eb',
  orange: '#ff6700',
  green: '#14815c',
  purple: '#7952aa',
  red: '#c64b53',
  teal: '#087f9b',
}
const noSources = []

function colorValue(name) {
  const color = name.toLowerCase()
  if (/^#[\da-f]{6}$/.test(color)) return color
  if (Object.hasOwn(colors, color)) return colors[color]
  throw new Error('Use a supported color such as black, white, grey, blue, or a six-digit hex color.')
}

function requestedPresentation(prompt) {
  if (/^(?:change|set|update)\s+(?:the\s+)?labels?\s+(?:of|for)\s+(?:the\s+)?(?:chart|graph)\b/i.test(prompt)) {
    return null
  }
  const rename = /^(?:please\s+)?(?:rename (?:(?:this|the) )?dashboard|(?:change|set) (?:(?:this|the) )?(?:dashboard )?title) to\s+(.+)$/i.exec(prompt)
  if (rename) {
    const rawTitle = rename[1].trim()
    const quotedTitle = /^["“]([^"”]*)["”][.!]?$/.exec(rawTitle)
    if (!quotedTitle && (/^["“]/.test(rawTitle) || /\b(?:and|then)\s+(?:make|change|set|rename)\b/i.test(rawTitle))) {
      throw new Error('Send the new dashboard title as a separate request.')
    }
    const title = quotedTitle ? quotedTitle[1].trim() : rawTitle
    if (!title || title.length > 120) throw new Error('Use a title between 1 and 120 characters.')
    return { patch: { title }, answer: `Renamed the dashboard to “${title}”.` }
  }
  const recolor = /^(?:please\s+)?(?:(?:change|set) (?:the )?(?:chart|graph) colou?r to|make (?:the )?(?:charts?|graphs?))\s+(#[\da-f]{6}|[a-z]+)[.!]?$/i.exec(prompt)
  if (recolor) {
    const color = recolor[1].toLowerCase()
    return { patch: { chart_color: colorValue(color) }, answer: `Changed the primary chart color to ${color}.` }
  }
  const directInstruction = /^(?:(?:yes|okay|sure)[,\s]+)?(?:please\s+)?(?:change|set|make|use)\b/i.test(prompt)
  const clarifiedInstruction = /\basking you to (?:change|set|make|use)\b/i.test(prompt)
  if (!directInstruction && !clarifiedInstruction) return null
  const colorToken = '(#[\\da-f]{6}|[a-z]+)'
  const connective = '(?!(?:and|or|as|where|with|on|by|for|into|to)\\b)'
  const background = [
    new RegExp(`\\bbackground(?:\\s+colou?r)?\\s+(?:(?:to|into)\\s+)?${connective}${colorToken}(?=\\b|$)`, 'i').exec(prompt),
    new RegExp(`${colorToken}\\s+as\\s+(?:the\\s+)?(?:[a-z]+\\s+){0,2}background(?:\\s+colou?r)?\\b`, 'i').exec(prompt),
  ].filter(Boolean).sort((left, right) => left.index - right.index)[0]
  const labels = [
    new RegExp(`\\b(?:labels?|text)(?:\\s+colou?rs?)?\\s+(?:(?:to|into)\\s+)?${connective}${colorToken}(?=\\b|$)(?:\\s+and\\s+${connective}${colorToken}(?=\\b|$))?`, 'i').exec(prompt),
    new RegExp(`${colorToken}\\s+as\\s+(?:(?:the|all)\\s+)?labels?\\b`, 'i').exec(prompt),
  ].filter(Boolean).sort((left, right) => left.index - right.index)[0]
  if (!background && !labels) return null

  const patch = {}
  const changes = []
  if (background) {
    patch.background_color = colorValue(background[1])
    changes.push(`the background to ${background[1].toLowerCase()}`)
  }
  if (labels) {
    patch.label_color = colorValue(labels[1])
    if (labels[2]) patch.muted_label_color = colorValue(labels[2])
    else if (labels[1]) patch.muted_label_color = patch.label_color
    changes.push(`labels to ${labels.slice(1).filter(Boolean).join(' and ').toLowerCase()}`)
  }
  return { patch, answer: `Changed ${changes.join(' and ')}.` }
}

function isDarkColor(color) {
  if (!/^#[\da-f]{6}$/i.test(color)) return false
  const [red, green, blue] = color.slice(1).match(/../g).map((channel) => Number.parseInt(channel, 16))
  return red * 0.2126 + green * 0.7152 + blue * 0.0722 < 128
}

function DashboardData({ id, open, sources, snapshot }) {
  const [loaded, setLoaded] = useState(null)
  useEffect(() => {
    if (!open || !sources.length || loaded?.sources === sources) return undefined
    const controller = new AbortController()
    const files = new Map()
    Promise.all(sources.map(async ({ dataset_id, file_id, table_index }) => {
      const key = `${dataset_id}/${file_id}`
      if (!files.has(key)) files.set(key, getDatasetFile(dataset_id, file_id, controller.signal))
      try {
        const file = await files.get(key)
        const table = fileTables(file)[table_index ?? 0]
        return table ? { ...table, filename: file.filename, key: `${key}/${table_index ?? 0}` } : null
      } catch {
        return null
      }
    })).then((tables) => {
      if (!controller.signal.aborted) setLoaded({ sources, tables: tables.filter(Boolean) })
    })
    return () => controller.abort()
  }, [loaded, open, sources])

  const tables = snapshot ? [snapshot] : loaded?.sources === sources ? loaded.tables : []
  return (
    <aside id={id} className="dashboard-studio-side visualization-surface" aria-label="Dashboard data" hidden={!open}>
      <h3>Data</h3>
      {sources.length > 0 && loaded?.sources !== sources && <p role="status" className="muted">Loading tables…</p>}
      {tables.length === 0 && (sources.length === 0 || loaded?.sources === sources) && (
        <p className="muted">Source tables are unavailable for this dashboard.</p>
      )}
      {tables.map((table) => (
        <details className="dashboard-studio-table" key={table.key} open>
          <summary>{table.name}</summary>
          <p className="muted">
            {table.filename}{Number.isInteger(table.rowCount) && ` · ${table.rowCount.toLocaleString()} rows`}
          </p>
          <ul aria-label={`${table.name} columns`}>
            {table.columns.map((column, index) => <li key={`${column}-${index}`}>{column}</li>)}
          </ul>
        </details>
      ))}
      {loaded?.sources === sources && tables.length > 0 && tables.length < sources.length && (
        <p className="muted">Some source tables are unavailable.</p>
      )}
    </aside>
  )
}

export default function DashboardWorkspace({
  title, presentation = {}, sources = noSources, snapshot, evidence, onPresentationChange, onOpen,
  design, onDesignChange, exportReady = true, children,
}) {
  const [editing, setEditing] = useState(false)
  const [dataOpen, setDataOpen] = useState(false)
  const [mobilePanel, setMobilePanel] = useState('dashboard')
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState('')
  const canvas = useRef(null)
  const conversationId = useRef(null)
  const transcript = useRef(null)
  const dataId = useId()
  const customized = Boolean(presentation.background_color || presentation.label_color || presentation.muted_label_color)
  const colorStyle = {
    '--dashboard-chart-color': presentation.chart_color,
    '--dashboard-background': presentation.background_color,
    '--dashboard-label': presentation.label_color,
    '--dashboard-muted-label': presentation.muted_label_color,
  }

  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight
  }, [messages, editing, mobilePanel])

  function toggleData(open) {
    setDataOpen(open)
    setMobilePanel((current) => {
      if (open) return 'data'
      return current === 'data' ? 'dashboard' : current
    })
  }

  async function downloadPdf() {
    setExporting(true)
    setExportError('')
    const dashboard = canvas.current
    try {
      const { exportDashboardPdf } = await import('./dashboardPdf')
      await exportDashboardPdf(dashboard, title)
    } catch {
      setExportError('The PDF could not be created. Try downloading it again.')
    } finally {
      setExporting(false)
    }
  }

  async function submit(event) {
    event.preventDefault()
    const prompt = draft.trim()
    if (!prompt || sending) return
    setDraft('')
    setSending(true)
    setMessages((current) => [...current, { role: 'user', text: prompt }])
    let text
    try {
      const designEdit = parseSalesDesignPrompt(prompt, design)
      if (designEdit) {
        if (designEdit.error) {
          text = designEdit.error
        } else if (!onDesignChange) {
          text = 'Chart type, creation, labels, and layout editing are not enabled for this dashboard.'
        } else {
          await onDesignChange(designEdit.design)
          text = designEdit.answer
        }
      } else {
        const edit = requestedPresentation(prompt)
        if (edit) {
          await onPresentationChange(edit.patch)
          text = edit.answer
        } else if (/^(?:i(?:'m| am) (?:speaking|talking) about|i mean) (?:this |the )?dashboard[.!]?$/i.test(prompt)) {
          text = `You’re editing “${title}”. You can change its title, background, label colors, or chart color here.`
        } else {
          if (!conversationId.current) {
            const datasets = new Set(sources.map((source) => source.dataset_id))
            const scope = datasets.size === 1 ? { dataset_id: [...datasets][0] } : {}
            const conversation = await createConversation({ title: `Dashboard · ${title}`.slice(0, 160), ...scope })
            conversationId.current = conversation.id
          }
          const context = JSON.stringify({ title, ...evidence })
          const dashboard = context.length <= 4000 ? context : JSON.stringify({ title, sources: sources.slice(0, 12) })
          const response = await sendDashboardMessage(conversationId.current, prompt, dashboard)
          text = response.assistant_message.content
          const warning = response.assistant_message.metadata?.warnings?.[0]
          if (warning) text += `\n\n${warning}`
        }
      }
    } catch (error) {
      text = error.message || 'The dashboard assistant could not complete this request.'
    } finally {
      setMessages((current) => [...current, { role: 'assistant', text }])
      setSending(false)
    }
  }

  return (
    <section className={`dashboard-studio ${editing ? 'is-editing' : ''}`} aria-label="Dashboard workspace">
      <div className="dashboard-studio-toolbar">
        {editing && (
          <div className="dashboard-studio-panel-controls" role="group" aria-label="Editor panels">
            <button
              className="button button-secondary dashboard-studio-data-toggle"
              type="button"
              aria-controls={dataId}
              aria-expanded={dataOpen}
              onClick={() => toggleData(!dataOpen)}
            >
              <span aria-hidden="true">{dataOpen ? '←' : '→'}</span>
              {dataOpen ? 'Hide data' : 'Show data'}
            </button>
            {['dashboard', 'chat'].map((panel) => (
              <button key={panel} type="button" className="button button-secondary dashboard-studio-mobile-tab" aria-pressed={mobilePanel === panel} onClick={() => {
                setDataOpen(false)
                setMobilePanel(panel)
              }}>
                {panel}
              </button>
            ))}
          </div>
        )}
        {exportReady && (
          <button className="button button-secondary" type="button" disabled={exporting} onClick={downloadPdf}>
            {exporting ? 'Preparing PDF…' : 'Download PDF'}
          </button>
        )}
        <button className="button button-secondary" type="button" aria-expanded={editing} onClick={() => {
          setEditing(!editing)
          if (!editing) onOpen?.()
        }}>
          {editing ? 'Close designer' : 'Design dashboard'}
        </button>
      </div>
      {exportError && <p className="dashboard-error" role="alert">{exportError}</p>}
      <div className="dashboard-studio-layout" data-panel={mobilePanel} data-data-open={dataOpen}>
        {editing && <DashboardData id={dataId} open={dataOpen} sources={sources} snapshot={snapshot} />}
        <div
          ref={canvas}
          className={`dashboard-studio-canvas ${editing || customized ? 'visualization-surface' : ''} ${customized ? 'has-custom-palette' : ''}`}
          aria-label="Dashboard canvas"
          data-dark-surface={isDarkColor(presentation.background_color)}
          style={colorStyle}
        >
          {children}
        </div>
        {editing && (
          <aside className="dashboard-studio-chat" aria-label="Dashboard designer">
            <div>
              <h3>Dashboard designer</h3>
              <p className="muted">{title}</p>
            </div>
            <div className="dashboard-studio-transcript" ref={transcript} role="log" aria-label="Dashboard messages">
              {messages.length === 0 && (
                <p className="muted">
                  Try “Add a cumulative sales line chart”, “Add a histogram of monthly sales”,
                  “Change labels of chart Monthly sales to Jan, Feb, Mar, Apr”,
                  “Move chart Sales by region before chart Monthly sales”, or “Use stacked layout”.
                  You can also rename charts and change the dashboard title, colors, and background.
                  {onDesignChange && ' To change the category mix, try “Change Sales mix by category to a pie chart.”'}
                </p>
              )}
              {messages.map(({ role, text }, index) => (
                <p key={index} className={`dashboard-studio-message is-${role}`}>
                  <strong>{role === 'user' ? 'You' : 'InsightOS'}</strong>
                  {text}
                </p>
              ))}
              {sending && <p className="muted" role="status">Working on your request…</p>}
            </div>
            <form onSubmit={submit} className="dashboard-studio-composer">
              <label htmlFor="dashboard-chat-input" className="visually-hidden">Dashboard design prompt</label>
              <textarea
                id="dashboard-chat-input"
                rows={3}
                maxLength={3600}
                value={draft}
                placeholder="Describe a dashboard change…"
                disabled={sending}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault()
                    event.currentTarget.form.requestSubmit()
                  }
                }}
              />
              <button className="button button-primary" type="submit" disabled={sending || !draft.trim()}>
                Apply prompt
              </button>
            </form>
          </aside>
        )}
      </div>
    </section>
  )
}
