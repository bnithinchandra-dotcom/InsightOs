import { ChartCard } from './Dashboards'
import DatasetTablePreview from './DatasetTablePreview'

export default function VisualizationCanvas({
  artifacts,
  activeArtifactId,
  onSelectArtifact,
  selectedTable,
  conversationScopeFixed = false,
  onSave,
  onReturnToConversation,
  onOpenDataExplorer,
  dataExplorerOpen,
  onOpenAssistant,
  assistantOpen = true,
}) {
  const activeArtifact = artifacts.find((artifact) => artifact.id === activeArtifactId)
    ?? artifacts[artifacts.length - 1]

  return (
    <section className="adaptive-visualization-canvas visualization-surface" aria-label="Visualization Canvas">
      <header className="adaptive-canvas-heading">
        <div>
          <p className="eyebrow">Analytical workspace</p>
          <h2>{selectedTable ? selectedTable.name : activeArtifact?.title ?? 'Results canvas'}</h2>
          <p className="adaptive-canvas-context">
            {selectedTable
              ? `${selectedTable.fileName} · ${Number.isFinite(selectedTable.rowCount) ? selectedTable.rowCount.toLocaleString() : 'Rows unavailable'} rows · ${Number.isFinite(selectedTable.columnCount) ? selectedTable.columnCount : 'Columns unavailable'} columns`
              : activeArtifact ? 'Generated from this conversation' : 'Evidence-backed results from this conversation'}
          </p>
        </div>
        <div className="adaptive-canvas-actions">
          {!dataExplorerOpen && (
            <button type="button" className="button button-secondary" onClick={onOpenDataExplorer}>
              Open Data Explorer
            </button>
          )}
          {!assistantOpen && (
            <button type="button" className="button button-secondary" onClick={onOpenAssistant}>
              Open Assistant
            </button>
          )}
          <button
            type="button"
            className="adaptive-icon-button"
            aria-label="Close workspace"
            title="Close workspace and return to chat"
            onClick={onReturnToConversation}
          >
            <span aria-hidden="true">×</span>
          </button>
        </div>
      </header>

      {selectedTable ? (
        <div className="adaptive-table-inspection">
          <h3>{selectedTable.fileName} · {selectedTable.name}</h3>
          <p>
            {Number.isFinite(selectedTable.rowCount) ? `${selectedTable.rowCount.toLocaleString()} rows` : 'Row count unavailable'}
            {' · '}
            {Number.isFinite(selectedTable.columnCount) ? `${selectedTable.columnCount} columns` : 'Column count unavailable'}
          </p>
          {selectedTable.columns.length > 0 ? (
            <div className="adaptive-column-grid" aria-label="Table columns">
              {selectedTable.columns.map((column) => <span key={column}>{column}</span>)}
            </div>
          ) : (
            <p className="adaptive-panel-empty">Column details are not present in the available dataset metadata.</p>
          )}
          <DatasetTablePreview
            key={`${selectedTable.datasetId}/${selectedTable.fileId}/${selectedTable.tableIndex}`}
            table={selectedTable}
          />
          {conversationScopeFixed && (
            <p className="adaptive-scope-notice" role="note">
              This table selection is for inspection only; it does not change the active conversation&apos;s data scope.
            </p>
          )}
        </div>
      ) : artifacts.length === 0 ? (
        <div className="adaptive-canvas-empty">
          <span aria-hidden="true">◫</span>
          <h3>No visualization results yet</h3>
        </div>
      ) : (
        <div className="adaptive-artifact-content">
          {artifacts.length > 1 && (
            <nav className="adaptive-artifact-tabs" aria-label="Generated artifacts">
              {artifacts.map((artifact, index) => (
                <button
                  type="button"
                  key={artifact.id}
                  className={(activeArtifact?.id ?? '') === artifact.id ? 'is-active' : ''}
                  onClick={() => onSelectArtifact(artifact.id)}
                >
                  {artifact.title || `Result ${index + 1}`}
                </button>
              ))}
            </nav>
          )}
          {activeArtifact && (
            <article className="adaptive-artifact">
              {activeArtifact.dashboardId && (
                <a className="button button-secondary" href={`#dashboards?dashboardId=${encodeURIComponent(activeArtifact.dashboardId)}`}>
                  Open saved dashboard
                </a>
              )}
              {activeArtifact.reference && (
                <button
                  className="button button-secondary adaptive-artifact-save"
                  type="button"
                  onClick={() => onSave(activeArtifact.reference)}
                >
                  Save to dashboard
                </button>
              )}
              {activeArtifact.summary && <p className="adaptive-artifact-summary">{activeArtifact.summary}</p>}
              {Boolean(activeArtifact.metrics?.length) && (
                <dl className="canvas-metrics" aria-label="Analysis measurements">
                  {activeArtifact.metrics.map(({ label, value }, index) => (
                    <div key={`${label}-${index}`}>
                      <dt>{label}</dt>
                      <dd>{value.toLocaleString(undefined, { maximumFractionDigits: 6 })}</dd>
                    </div>
                  ))}
                </dl>
              )}
              {Array.isArray(activeArtifact.layout) && activeArtifact.layout.length > 0 ? (
                <div className="dashboard-section-chart-grid has-saved-layout" aria-label="Dashboard charts">
                  {activeArtifact.charts.map((chart, index) => {
                    const position = activeArtifact.layout.find((item) => item.chart_index === index)
                    return (
                      <div
                        key={`${chart.title}-${chart.x_field}-${chart.y_field}`}
                        className={position ? 'dashboard-chart-placement' : undefined}
                        style={position ? {
                          gridColumn: `${position.x + 1} / span ${position.width}`,
                          gridRow: `${position.y + 1} / span ${position.height}`,
                        } : undefined}
                      >
                        <ChartCard chart={chart} />
                      </div>
                    )
                  })}
                </div>
              ) : activeArtifact.charts.map((chart) => (
                <ChartCard
                  chart={chart}
                  key={`${chart.title}-${chart.x_field}-${chart.y_field}`}
                />
              ))}
              {activeArtifact.findings.length > 0 && (
                <section className="adaptive-report-findings" aria-label="Report findings">
                  <h4>Findings</h4>
                  {activeArtifact.findings.map((finding, index) => (
                    <p key={finding.id ?? finding.statement ?? index}>
                      {finding.statement ?? String(finding)}
                    </p>
                  ))}
                </section>
              )}
              {activeArtifact.warnings.map((warning, index) => (
                <p className="chat-warning" key={`${warning}-${index}`}>{warning}</p>
              ))}
            </article>
          )}
        </div>
      )}
    </section>
  )
}
