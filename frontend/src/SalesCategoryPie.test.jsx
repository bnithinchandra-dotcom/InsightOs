import { afterEach, describe, expect, it } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import SalesCategoryPie from './SalesCategoryPie'

afterEach(cleanup)

function renderValues(values) {
  const entries = values.map(([label, value]) => ({ id: label, label, value, color: 'blue' }))
  render(<SalesCategoryPie entries={entries} formatValue={String} formatShare={(share) => `${share * 100}%`} />)
}

describe('category pie data handling', () => {
  it.each([
    [],
    [['Missing', null], ['Zero', 0], ['Return', -5]],
  ].map((values) => ({ values })))('shows an empty state for $values', ({ values }) => {
    renderValues(values)
    expect(screen.getByText('No positive sales to plot.')).toBeTruthy()
    expect(screen.queryByRole('img')).toBeNull()
    const rows = within(screen.getByRole('list')).queryAllByRole('listitem')
    expect(rows.map(({ textContent }) => textContent)).toEqual(values.length
      ? ['MissingNo data—', 'Zero0—', 'Return-5—']
      : [])
  })

  it('uses a full circle for one positive value and does not draw zero, missing, or negative values', () => {
    renderValues([['Equipment', 25], ['Zero', 0], ['Missing', null], ['Return', -10]])
    const pie = screen.getByRole('img')
    expect(pie.querySelectorAll('circle')).toHaveLength(1)
    expect(pie.querySelector('path')).toBeNull()
    expect(pie.querySelector('title').textContent).toBe('Equipment: 25 (100%)')
    expect(within(screen.getByRole('list')).getAllByRole('listitem').map(({ textContent }) => textContent))
      .toEqual(['Equipment25100%', 'Zero00%', 'MissingNo data—', 'Return-10—'])
  })
})
