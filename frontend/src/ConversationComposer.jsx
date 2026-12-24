import { useRef, useState } from 'react'

const ACCEPTED_FILES = '.csv,.tsv,.xlsx,.json,.parquet,.xml'
const ACCEPTED_EXTENSIONS = new Set(ACCEPTED_FILES.split(','))

export default function ConversationComposer({
  draft,
  sending,
  submitDisabled = false,
  onDraftChange,
  onSubmit,
  contextControls,
  selectedSource,
  sourceLabel,
  onSourceChange,
  inputRef,
  allowFileUpload = true,
}) {
  const fileInput = useRef(null)
  const addDataButton = useRef(null)
  const [fileError, setFileError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [sourcesOpen, setSourcesOpen] = useState(false)
  const [showDatasets, setShowDatasets] = useState(false)
  const [showPaste, setShowPaste] = useState(false)
  const [pastedData, setPastedData] = useState('')
  const [acceptedFiles, setAcceptedFiles] = useState(ACCEPTED_FILES)

  function closeSources() {
    setSourcesOpen(false)
    setShowDatasets(false)
    setShowPaste(false)
    setPastedData('')
  }

  function chooseFile(file) {
    if (file && !sending) {
      const extension = `.${file.name.split('.').pop().toLowerCase()}`
      if (ACCEPTED_EXTENSIONS.has(extension)) {
        setFileError('')
        onSourceChange?.(file)
        closeSources()
      } else {
        setFileError('Choose a CSV, TSV, XLSX, JSON, Parquet, or XML file.')
      }
    }
    if (fileInput.current) fileInput.current.value = ''
  }

  function openFilePicker(accept) {
    setAcceptedFiles(accept)
    if (fileInput.current) {
      fileInput.current.accept = accept
      fileInput.current.click()
    }
  }

  function usePastedData() {
    const data = pastedData.trim()
    const [extension, mime] = /^[\[{]/.test(data)
      ? ['json', 'application/json']
      : data.split(/\r?\n/, 1)[0].includes('\t')
        ? ['tsv', 'text/tab-separated-values']
        : ['csv', 'text/csv']
    if (data) chooseFile(new File([data], `pasted-data.${extension}`, { type: mime }))
  }

  function handleDrop(event) {
    event.preventDefault()
    setDragging(false)
    if (allowFileUpload) chooseFile(event.dataTransfer.files?.[0])
  }

  function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      event.currentTarget.form?.requestSubmit()
    }
  }

  return (
    <form
      className={`conversation-composer ${dragging ? 'is-dragging' : ''}`}
      onSubmit={onSubmit}
      onDragEnter={(event) => { event.preventDefault(); if (allowFileUpload) setDragging(true) }}
      onDragOver={(event) => event.preventDefault()}
      onDragLeave={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false)
      }}
      onDrop={handleDrop}
      aria-label="Message the assistant"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && sourcesOpen) {
          closeSources()
          addDataButton.current?.focus()
        }
      }}
    >
      <label className="visually-hidden" htmlFor="conversation-message">Your message</label>
      <textarea
        ref={inputRef}
        id="conversation-message"
        value={draft}
        onChange={(event) => onDraftChange(event.target.value)}
        onKeyDown={handleKeyDown}
        maxLength={8000}
        placeholder="Ask anything…"
        disabled={sending}
        rows={2}
      />
      {selectedSource && (
        <div className="local-file-notice" role="status">
          <strong>{selectedSource.file.name}</strong>
          <span>{sending ? 'Preparing data…' : 'Ready to upload when you send'}</span>
          <button type="button" className="text-button" disabled={sending} onClick={() => onSourceChange(null)}>
            Remove
          </button>
        </div>
      )}
      {!selectedSource && sourceLabel && <div className="local-file-notice"><strong>{sourceLabel}</strong></div>}
      {fileError && <p className="composer-file-error" role="alert">{fileError}</p>}
      {dragging && <span className="composer-drop-hint" aria-live="polite">Drop to select a local file</span>}
      <div className="composer-actions">
        <input
          ref={fileInput}
          className="visually-hidden"
          type="file"
          accept={acceptedFiles}
          aria-hidden="true"
          tabIndex={-1}
          onChange={(event) => chooseFile(event.target.files?.[0])}
        />
        <div className="composer-context-actions">
          <button
            className="composer-attach"
            ref={addDataButton}
            type="button"
            aria-label="Add data"
            aria-controls="composer-data-sources"
            aria-expanded={sourcesOpen}
            disabled={sending}
            onClick={() => sourcesOpen ? closeSources() : setSourcesOpen(true)}
          >
            <span aria-hidden="true">+</span>
          </button>
        </div>
        <div className="composer-submit-actions">
          <button
            className="composer-send"
            type="submit"
            aria-label={sending ? 'Sending message' : 'Send message'}
            title={sending ? 'Sending message' : 'Send message'}
            disabled={!draft.trim() || sending || submitDisabled}
          >
            {sending ? (
              <span className="composer-send-spinner" aria-hidden="true" />
            ) : (
              <svg aria-hidden="true" viewBox="0 0 20 20" fill="none">
                <path d="M10 15V5m0 0L6 9m4-4 4 4" />
              </svg>
            )}
          </button>
        </div>
      </div>
      {sourcesOpen && (
        <section className="composer-source-panel" id="composer-data-sources" aria-label="Data sources">
          <div className="composer-source-heading">
            <h2>Add data</h2>
            <button type="button" className="text-button" onClick={closeSources} aria-label="Close data sources">×</button>
          </div>
          <div className="composer-source-grid">
            {allowFileUpload && <>
            <button type="button" className="composer-source-card" onClick={() => openFilePicker('.xlsx')}>
              <span className="composer-source-icon source-excel" aria-hidden="true">X</span>
              <strong>Excel workbook</strong>
              <small>.xlsx</small>
            </button>
            <button type="button" className="composer-source-card" onClick={() => openFilePicker(ACCEPTED_FILES)}>
              <span className="composer-source-icon source-file" aria-hidden="true">⇧</span>
              <strong>CSV or other file</strong>
              <small>CSV, JSON, TSV, Parquet, XML</small>
            </button>
            </>}
            {contextControls && (
              <button type="button" className="composer-source-card" aria-expanded={showDatasets}
                onClick={() => { setShowPaste(false); setShowDatasets(!showDatasets) }}>
                <span className="composer-source-icon source-dataset" aria-hidden="true">▤</span>
                <strong>Existing dataset</strong>
                <small>My Data</small>
              </button>
            )}
            {onSourceChange && (
              <button type="button" className="composer-source-card" aria-expanded={showPaste}
                onClick={() => { setShowDatasets(false); setShowPaste(!showPaste) }}>
                <span className="composer-source-icon source-file" aria-hidden="true">▧</span>
                <strong>Paste data</strong>
                <small>CSV, tab-separated, or JSON</small>
              </button>
            )}
            {onSourceChange && (
              <button type="button" className="composer-source-card" onClick={() => chooseFile(new File([
                JSON.stringify([{ amount: 10 }, { amount: 20 }, { amount: 30 }, { amount: 40 }]),
              ], 'sample-sales.json', { type: 'application/json' }))}>
                <span className="composer-source-icon source-dataset" aria-hidden="true">◇</span>
                <strong>Sample data</strong>
                <small>Try a small sales dataset</small>
              </button>
            )}
            <div className="composer-source-card source-unavailable" aria-disabled="true">
              <span className="composer-source-icon" aria-hidden="true">▱</span>
              <strong>SQL Server</strong>
              <small>Connector unavailable</small>
            </div>
            <div className="composer-source-card source-unavailable" aria-disabled="true">
              <span className="composer-source-icon" aria-hidden="true">▱</span>
              <strong>SharePoint</strong>
              <small>Connector unavailable</small>
            </div>
          </div>
          {showDatasets && (
            <div className="composer-existing-source">
              {contextControls}
              <button type="button" className="button button-secondary" onClick={closeSources}>Done</button>
            </div>
          )}
          {showPaste && (
            <div className="composer-paste-source">
              <label htmlFor="composer-pasted-data">Paste rows or JSON</label>
              <textarea id="composer-pasted-data" rows={4} value={pastedData}
                onChange={(event) => setPastedData(event.target.value)} />
              <button type="button" className="button button-secondary" disabled={!pastedData.trim()}
                onClick={usePastedData}>Use pasted data</button>
            </div>
          )}
        </section>
      )}
    </form>
  )
}
