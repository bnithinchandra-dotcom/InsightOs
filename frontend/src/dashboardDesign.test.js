import { describe, expect, it } from 'vitest'
import {
  DEFAULT_SALES_CHART_ORDER,
  normalizeSalesDesign,
  parseSalesDesignPrompt,
} from './dashboardDesign'

describe('sales dashboard design prompts', () => {
  it.each([
    ['Change chart Monthly sales to Revenue chart', 'Revenue'],
    ['Rename chart Monthly sales to Revenue', 'Revenue'],
    ['Change chart Monthly sales to Pie revenue chart', 'Pie revenue'],
    ['Rename chart Monthly sales to Pie chart', 'Pie chart'],
    ['Change chart Monthly sales to "Pie chart"', 'Pie chart'],
  ])('treats %s as a rename', (prompt, title) => {
    const initial = { ...normalizeSalesDesign(), chart_types: { 'category-mix': 'pie' } }
    expect(parseSalesDesignPrompt(prompt, initial).design)
      .toEqual({ ...initial, chart_titles: { 'monthly-sales': title } })
  })

  it.each([
    ['donut', 'pie'],
    ['pie', 'donut'],
  ])('converts %s to %s without changing a title containing type words', (from, to) => {
    const initial = { chart_titles: { 'category-mix': 'Pie and donut revenue' }, chart_types: { 'category-mix': from } }
    expect(parseSalesDesignPrompt(`Change chart Pie and donut revenue to a ${to} chart`, initial).design)
      .toEqual({ chart_types: { 'category-mix': to } })
  })

  it.each([
    'Change chart Monthly sales to a radar chart',
    'Set the chart type of Monthly sales to radar',
    'Change chart Monthly sales to pie chart',
  ])('does not rename when the requested chart type is unsupported: %s', (prompt) => {
    expect(parseSalesDesignPrompt(prompt, {})).toEqual({ error: expect.stringMatching(/chart type is unsupported/) })
  })

  it.each([
    'Change chart Shared to Revenue chart',
    'Rename chart Shared to Revenue',
    'Change chart Shared to a pie chart',
  ])('makes no change when the target is ambiguous: %s', (prompt) => {
    const design = { chart_titles: { 'monthly-sales': 'Shared', 'category-mix': 'Shared' } }
    expect(parseSalesDesignPrompt(prompt, design)).toEqual({ error: expect.stringMatching(/exactly one/) })
  })

  it.each([
    'Rename chart to Revenue',
    'Change chart to Revenue chart',
    'Change chart to a pie chart',
    'Change to a pie chart',
  ])('makes no change when the target is missing: %s', (prompt) => {
    expect(parseSalesDesignPrompt(prompt, {})).toEqual({ error: expect.any(String) })
  })

  it('recognizes the reported request and returns only a chart type patch keyed by ID', () => {
    expect(parseSalesDesignPrompt('Change Sales mix by category to a pie chart.', {})).toEqual({
      design: { chart_types: { 'category-mix': 'pie' } },
      answer: 'Changed "Sales mix by category" to a pie chart.',
    })
  })

  it('resolves exact displayed titles and IDs without guessing among similar charts', () => {
    const design = { chart_titles: { 'category-mix': 'Sales breakdown', 'sales-by-region': 'Sales breakdown by region' } }
    expect(parseSalesDesignPrompt('Convert "Sales breakdown" to a pie chart', design).design)
      .toEqual({ chart_types: { 'category-mix': 'pie' } })
    expect(parseSalesDesignPrompt('Switch chart category-mix to a pie chart', design).design)
      .toEqual({ chart_types: { 'category-mix': 'pie' } })
    expect(parseSalesDesignPrompt('Set the chart type of category-mix to pie', design).design)
      .toEqual({ chart_types: { 'category-mix': 'pie' } })
    expect(parseSalesDesignPrompt('Change Sales to a pie chart', design).error).toMatch(/full displayed title/)
    expect(parseSalesDesignPrompt('Change Sales mix by category to a pie chart', design).error).toMatch(/exactly one/)
  })

  it('rejects duplicate titles and collisions with a stable ID', () => {
    for (const name of ['Sales mix by category', 'category-mix']) {
      const design = { chart_titles: { 'sales-by-region': name } }
      expect(parseSalesDesignPrompt(`Change ${name} to a pie chart`, design))
        .toEqual({ error: expect.stringMatching(/sales-by-region, category-mix/) })
    }
  })

  it('rejects unsupported types, inactive charts, and no-op changes', () => {
    expect(parseSalesDesignPrompt('Change Sales mix by category to a radar chart', {}))
      .toEqual({ error: expect.stringMatching(/radar chart type is unsupported/) })
    expect(parseSalesDesignPrompt('Change Monthly sales to a pie chart', {}))
      .toEqual({ error: expect.stringMatching(/pie chart type is unsupported/) })
    expect(parseSalesDesignPrompt('Change category-mix to a pie chart', { chart_order: ['monthly-sales'] }))
      .toEqual({ error: expect.stringMatching(/exactly one/) })
    expect(parseSalesDesignPrompt('Change category-mix to a donut chart', {}))
      .toEqual({ error: expect.stringMatching(/already uses/) })
  })

  it('validates stored type overrides against renderer support', () => {
    expect(normalizeSalesDesign({ chart_types: { 'category-mix': 'pie', 'monthly-sales': 'pie', bogus: 'line' } }).chart_types)
      .toEqual({ 'category-mix': 'pie' })
  })

  it('adds supported line and histogram charts using the available sales data', () => {
    const line = parseSalesDesignPrompt('Add a cumulative sales line chart', {})
    const histogram = parseSalesDesignPrompt('Add a histogram of monthly sales', line.design)

    expect(line.design.chart_order).toContain('cumulative-sales')
    expect(histogram.design.chart_order).toContain('monthly-sales-histogram')
    expect(parseSalesDesignPrompt('Add a histogram of monthly sales', histogram.design).error).toMatch(/already on this dashboard/)
  })

  it('renames chart titles, changes axis labels, and moves chart positions', () => {
    const initial = normalizeSalesDesign()
    const renamed = parseSalesDesignPrompt('Rename chart Monthly sales to Revenue trend', initial)
    const relabeled = parseSalesDesignPrompt(
      'Change labels of chart Revenue trend to Jan, Feb, Mar, Apr',
      renamed.design,
    )
    const moved = parseSalesDesignPrompt(
      'Move chart Sales by region before chart Revenue trend',
      relabeled.design,
    )

    expect(renamed.design.chart_titles['monthly-sales']).toBe('Revenue trend')
    expect(relabeled.design.chart_labels['monthly-sales']).toEqual(['Jan', 'Feb', 'Mar', 'Apr'])
    expect(moved.design.chart_order.slice(0, 2)).toEqual(['sales-by-region', 'monthly-sales'])
  })

  it('supports swapping and layout prompts while rejecting invalid label counts', () => {
    const swapped = parseSalesDesignPrompt(
      'Replace the positions of graphs Monthly sales and Sales by region',
      normalizeSalesDesign(),
    )
    const stacked = parseSalesDesignPrompt('Use stacked layout', swapped.design)
    const invalidLabels = parseSalesDesignPrompt(
      'Change labels of chart Monthly sales to Jan, Feb',
      stacked.design,
    )

    expect(swapped.design.chart_order.slice(0, 2)).toEqual(['sales-by-region', 'monthly-sales'])
    expect(stacked.design.chart_layout).toBe('stacked')
    expect(invalidLabels.error).toMatch(/Provide 4 comma-separated labels/)
  })

  it('does not treat supported appearance prompts as chart-structure edits', () => {
    expect(parseSalesDesignPrompt('Change chart color to orange', {})).toBeNull()
    expect(parseSalesDesignPrompt('Change labels to #111111 and #666666', {})).toBeNull()
  })

  it('sanitizes stored chart order and design choices', () => {
    expect(normalizeSalesDesign({
      chart_order: ['monthly-sales', 'unknown', 'monthly-sales', 'monthly-sales-histogram'],
      chart_layout: 'unsupported',
      chart_labels: { 'monthly-sales': ['Jan', 'Feb'] },
    })).toEqual({
      chart_order: ['monthly-sales', 'monthly-sales-histogram'],
      chart_titles: {},
      chart_labels: {},
      chart_layout: 'grid',
    })
    expect(DEFAULT_SALES_CHART_ORDER).toHaveLength(4)
  })
})
