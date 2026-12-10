import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import SalesDashboard from './SalesDashboard'
import { salesPresentationKey } from './salesDashboardPresentation'

vi.mock('./api', () => ({
  createConversation: vi.fn(),
  getDatasetFile: vi.fn(),
  sendDashboardMessage: vi.fn(),
}))

afterEach(() => {
  cleanup()
  localStorage.removeItem(salesPresentationKey(91))
  localStorage.removeItem(salesPresentationKey(92))
})

async function applyPrompt(prompt, response) {
  fireEvent.change(screen.getByRole('textbox', { name: 'Dashboard design prompt' }), {
    target: { value: prompt },
  })
  fireEvent.click(screen.getByRole('button', { name: 'Apply prompt' }))
  await screen.findByText(response)
}

describe('sales dashboard designer', () => {
  it('renders the reported change immediately using the same data and preserves the saved design', async () => {
    const key = salesPresentationKey(91)
    const saved = {
      title: 'Sales review',
      chart_color: '#123456',
      background_color: '#ffffff',
      chart_order: ['category-mix', 'sales-by-region', 'monthly-sales'],
      chart_layout: 'stacked',
      chart_titles: { 'sales-by-region': 'Regional revenue' },
      chart_labels: { 'category-mix': ['Gear', 'Supplies', 'Accessories'] },
      chart_types: { 'sales-by-region': 'bar' },
    }
    localStorage.setItem(key, JSON.stringify(saved))
    render(<SalesDashboard accountId={91} />)
    const canvas = within(screen.getByLabelText('Dashboard canvas'))
    expect(canvas.getByRole('img', { name: /Donut chart/ })).toBeTruthy()
    const chart = canvas.getByRole('heading', { name: 'Sales mix by category' }).closest('article')
    const description = within(chart).getByText('Share of recorded sales.')
    const region = canvas.getByRole('heading', { name: 'Regional revenue' }).closest('article')
    const originalRegion = region.outerHTML

    fireEvent.click(screen.getByRole('button', { name: 'Design dashboard' }))
    await applyPrompt('Change Sales mix by category to a pie chart.', 'Changed "Sales mix by category" to a pie chart.')

    const pie = canvas.getByRole('img', { name: /Pie chart/ })
    expect(canvas.queryByRole('img', { name: /Donut chart/ })).toBeNull()
    expect(pie.closest('article')).toBe(chart)
    expect(within(chart).getByText('Share of recorded sales.')).toBe(description)
    expect(region.outerHTML).toBe(originalRegion)
    expect([...pie.querySelectorAll('title')].map(({ textContent }) => textContent)).toEqual([
      'Gear: $2,800 (56%)', 'Supplies: $1,500 (30%)', 'Accessories: $700 (14%)',
    ])
    expect(pie.querySelectorAll('path')).toHaveLength(3)
    expect(pie.getAttribute('viewBox')).toBe('0 0 160 160')
    expect(within(chart).getByRole('list', { name: 'Sales by category legend' }).textContent)
      .toBe('Gear$2,80056%Supplies$1,50030%Accessories$70014%')
    expect(JSON.parse(localStorage.getItem(key))).toEqual({
      ...saved,
      chart_types: { ...saved.chart_types, 'category-mix': 'pie' },
    })

    fireEvent.click(screen.getByRole('button', { name: 'Close designer' }))
    fireEvent.click(screen.getByRole('button', { name: 'Design dashboard' }))
    expect(canvas.getByRole('img', { name: /Pie chart/ })).toBeTruthy()

    await applyPrompt('Change category-mix to a donut chart', 'Changed "Sales mix by category" to a donut chart.')
    expect(canvas.getByRole('img', { name: /Donut chart/ })).toBeTruthy()
    expect(JSON.parse(localStorage.getItem(key))).toEqual({
      ...saved,
      chart_types: { ...saved.chart_types, 'category-mix': 'donut' },
    })
  })

  it('does not update the preview or claim success if saving fails', async () => {
    render(<SalesDashboard accountId={91} />)
    fireEvent.click(screen.getByRole('button', { name: 'Design dashboard' }))
    const storage = vi.spyOn(Storage.prototype, 'setItem').mockImplementationOnce(() => {
      throw new DOMException('Storage is full', 'QuotaExceededError')
    })
    try {
      await applyPrompt('Change Sales mix by category to a pie chart.', 'Storage is full')
      expect(screen.getByRole('img', { name: /Donut chart/ })).toBeTruthy()
      expect(screen.queryByRole('img', { name: /Pie chart/ })).toBeNull()
      expect(localStorage.getItem(salesPresentationKey(91))).toBeNull()
    } finally {
      storage.mockRestore()
    }
  })

  it('adds a line chart and histogram from prompts and persists the design per account', async () => {
    render(<SalesDashboard accountId={91} />)
    fireEvent.click(screen.getByRole('button', { name: 'Design dashboard' }))

    await applyPrompt(
      'Add a cumulative sales line chart',
      'Added the line chart “Cumulative sales”.',
    )
    expect(await screen.findByRole('img', { name: 'Cumulative sales line chart' })).toBeTruthy()

    await applyPrompt(
      'Add a histogram of monthly sales',
      'Added the histogram chart “Monthly sales distribution”.',
    )
    expect(await screen.findByRole('img', { name: 'Histogram of monthly sales' })).toBeTruthy()

    const saved = JSON.parse(localStorage.getItem(salesPresentationKey(91)))
    expect(saved.chart_order).toContain('cumulative-sales')
    expect(saved.chart_order).toContain('monthly-sales-histogram')
    expect(localStorage.getItem(salesPresentationKey(92))).toBeNull()
  })

  it('changes graph labels and order, selects a layout, and retains appearance prompts', async () => {
    render(<SalesDashboard accountId={92} />)
    fireEvent.click(screen.getByRole('button', { name: 'Design dashboard' }))

    await applyPrompt(
      'Change labels of chart Monthly sales to Jan, Feb, Mar, Apr',
      'Updated the labels for “Monthly sales”.',
    )
    await applyPrompt(
      'Move chart Sales by region before chart Monthly sales',
      'Moved “Sales by region” before “Monthly sales”.',
    )
    await applyPrompt('Use stacked layout', 'Changed the dashboard to the stacked layout.')
    await applyPrompt('Change chart color to orange', 'Changed the primary chart color to orange.')

    const charts = Array.from(document.querySelectorAll('.sales-chart[data-chart-id]'))
    const region = charts.findIndex((chart) => chart.dataset.chartId === 'sales-by-region')
    const monthly = charts.findIndex((chart) => chart.dataset.chartId === 'monthly-sales')
    const saved = JSON.parse(localStorage.getItem(salesPresentationKey(92)))

    expect(region).toBeLessThan(monthly)
    expect(document.querySelector('.sales-charts').dataset.layout).toBe('stacked')
    expect(saved.chart_labels['monthly-sales']).toEqual(['Jan', 'Feb', 'Mar', 'Apr'])
    expect(saved.chart_color).toBe('#ff6700')
  })
})
