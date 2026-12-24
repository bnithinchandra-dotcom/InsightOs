import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import VisualizationCanvas from './VisualizationCanvas'

describe('visualization canvas', () => {
  it('renders validated dashboard layout positions', () => {
    const artifact = {
      id: 'planner-result',
      kind: 'automatic dashboard',
      title: 'Dataset dashboard',
      summary: 'Verified chart results.',
      metrics: [],
      charts: [{
        title: 'Regional revenue',
        chart_type: 'horizontal_bar',
        x_field: 'region',
        y_field: 'revenue',
        data: {
          labels: ['North', 'South'],
          series: [{ name: 'revenue', values: [20, 10] }],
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
      warnings: [],
      reference: null,
    }

    const { container } = render(
      <VisualizationCanvas
        artifacts={[artifact]}
        activeArtifactId={artifact.id}
        onSelectArtifact={() => {}}
        selectedTable={null}
        onSave={() => {}}
        onReturnToConversation={() => {}}
        onOpenDataExplorer={() => {}}
        onOpenAssistant={() => {}}
      />,
    )

    const grid = container.querySelector('.dashboard-section-chart-grid.has-saved-layout')
    const placement = container.querySelector('.dashboard-chart-placement')
    expect(grid).toBeTruthy()
    expect(placement.style.gridColumn).toBe('1 / span 12')
    expect(placement.style.gridRow).toBe('1 / span 6')
    expect(screen.getByRole('heading', { name: 'Regional revenue' })).toBeTruthy()
  })
})
