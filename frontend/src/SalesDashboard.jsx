import { useState } from 'react'
import DashboardWorkspace from './DashboardWorkspace'
import data from './sales-dashboard-data.json'
import { readSalesPresentation, salesPresentationKey } from './salesDashboardPresentation'
import './SalesDashboard.css'

const wholeNumber = new Intl.NumberFormat('en-US')
const decimalNumber = new Intl.NumberFormat('en-US', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})
const dateLabel = new Intl.DateTimeFormat('en-US', {
  month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC',
})
const monthLabel = new Intl.DateTimeFormat('en-US', { month: 'short', timeZone: 'UTC' })
const percentage = new Intl.NumberFormat('en-US', { style: 'percent', maximumFractionDigits: 1 })
const dollars = (value) => `$${wholeNumber.format(value)}`
const decimalDollars = (value) => `$${decimalNumber.format(value)}`
const categoryColors = [
  'var(--chart-blue)',
  'color-mix(in srgb, var(--chart-blue) 65%, white)',
  'color-mix(in srgb, var(--chart-blue) 37%, white)',
]
const salesTable = {
  key: 'sales-sheet',
  name: 'Sheet1',
  filename: data.source,
  rowCount: data.rows,
  columns: ['Customer ID', 'Gender', 'Region', 'Age', 'Product Name', 'Category', 'Unit Price', 'Quantity', 'Total Price', 'Shipping Fee', 'Shipping Status', 'Order Date'],
}

function SalesPlot({ title, points, ticks, line = false }) {
  const width = 480
  const height = 200
  const left = 48
  const right = width - 24
  const top = 12
  const bottom = height - 28
  const x = (index) => left + 10 + (right - left - 20) * index / (points.length - 1)
  const y = (value) => bottom - (bottom - top) * value / ticks.at(-1)
  return (
    <svg className="sales-plot" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title}>
      {ticks.map((tick) => (
        <g key={tick}>
          <line className="sales-gridline" x1={left} x2={right} y1={y(tick)} y2={y(tick)} />
          <text x={left - 8} y={y(tick)} textAnchor="end" dominantBaseline="middle">
            {line && tick >= 1000 ? `$${tick / 1000}k` : dollars(tick)}
          </text>
        </g>
      ))}
      {line && <polyline className="sales-trend-line" points={points.map((point, index) => `${x(index)},${y(point.value)}`).join(' ')} />}
      {points.map(({ label, axisLabel, value, detail, partial }, index) => (
        <g key={label}>
          <circle className={`sales-point ${partial ? 'sales-point-partial' : ''}`} cx={x(index)} cy={y(value)} r={line ? 4 : 6}>
            <title>{label} · {line ? dollars(value) : decimalDollars(value)}{detail && ` · ${detail}`}</title>
          </circle>
          {axisLabel && <text x={x(index)} y={height - 8} textAnchor="middle">{axisLabel}</text>}
        </g>
      ))}
    </svg>
  )
}

function SalesChart({ title, description, children }) {
  return (
    <article className="sales-chart">
      <h3>{title}</h3>
      <p>{description}</p>
      {children}
    </article>
  )
}

export default function SalesDashboard() {
  const [presentation, setPresentation] = useState(readSalesPresentation)
  const title = presentation.title ?? 'Sales overview'

  function changePresentation(patch) {
    const next = { ...presentation, ...patch }
    window.localStorage.setItem(salesPresentationKey, JSON.stringify(next))
    setPresentation(next)
  }

  const metrics = [
    ['Recorded sales', dollars(data.sales), 'Sum of Total Price'],
    ['Units recorded', wholeNumber.format(data.units), 'Sum of Quantity'],
    ['Unique customers', wholeNumber.format(data.customers), 'Distinct customer IDs'],
    ['Average sale per row', decimalDollars(data.sales / data.rows), 'Total Price divided by sales rows'],
  ]
  const monthlyPoints = data.monthlySales.map(([month, value], index) => {
    const [year] = month.split('-')
    const shortMonth = monthLabel.format(new Date(`${month}-01`))
    const partial = index === data.monthlySales.length - 1
    return {
      label: `${shortMonth} ${year}`,
      axisLabel: partial ? `${shortMonth} ’${year.slice(-2)}` : index % 2 === 0 ? shortMonth : '',
      detail: partial ? 'Partial month' : '',
      partial,
      value,
    }
  })
  const quantityPoints = data.salesByQuantity.map(([quantity, sales, count]) => ({
    label: `${quantity} ${quantity === 1 ? 'unit' : 'units'}`,
    axisLabel: quantity,
    value: sales / count,
    detail: `${count} rows`,
  }))
  const categoryStops = data.categorySales.map(([, sales], index) => {
    const earlierSales = data.categorySales.slice(0, index).reduce((total, [, value]) => total + value, 0)
    const start = earlierSales / data.sales * 100
    const end = (earlierSales + sales) / data.sales * 100
    return `${categoryColors[index]} ${start}% ${end}%`
  })

  return (
    <DashboardWorkspace
      title={title}
      presentation={presentation}
      snapshot={salesTable}
      evidence={data}
      onPresentationChange={changePresentation}
    >
      <section className="sales-dashboard visualization-surface" aria-labelledby="sales-overview">
        <header className="sales-dashboard-heading">
          <div>
            <h2 id="sales-overview">{title}</h2>
            <p>{dateLabel.format(new Date(data.dateStart))} – {dateLabel.format(new Date(data.dateEnd))}</p>
          </div>
          <p>{data.source} · {wholeNumber.format(data.rows)} rows</p>
        </header>
        <dl className="sales-kpis" aria-label="Sales KPIs">
          {metrics.map(([label, value, definition]) => (
            <div className="sales-kpi" key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
              <dd className="sales-kpi-definition">{definition}</dd>
            </div>
          ))}
        </dl>
        <div className="sales-charts">
          <SalesChart title="Monthly sales" description="January 2024 includes January 1–3 only.">
            <SalesPlot title="Line chart of recorded sales by month" points={monthlyPoints} ticks={[0, 40000, 80000, 120000, 160000]} line />
            <details className="sales-chart-data">
              <summary>Monthly values</summary>
              <ul>{monthlyPoints.map(({ label, value, partial }) => <li key={label}><span>{label}{partial && ' (partial)'}</span><strong>{dollars(value)}</strong></li>)}</ul>
            </details>
          </SalesChart>
          <SalesChart title="Sales by region" description="Unknown includes rows without a named region.">
            <ul className="sales-region-list" aria-label="Bar chart of recorded sales by region">
              {data.regionalSales.map(([region, sales]) => (
                <li key={region}>
                  <span>{region}</span>
                  <span className="sales-bar-track" aria-hidden="true"><span style={{ width: `${sales / data.regionalSales[0][1] * 100}%` }} /></span>
                  <strong>{dollars(sales)}</strong>
                </li>
              ))}
            </ul>
          </SalesChart>
          <SalesChart title="Sales mix by category" description="Share of recorded sales.">
            <div className="sales-category-layout">
              <div className="sales-donut" role="img" aria-label="Donut chart of recorded sales by category" style={{ background: `conic-gradient(${categoryStops.join(', ')})` }} />
              <ul className="sales-category-legend">
                {data.categorySales.map(([category, sales], index) => (
                  <li key={category}>
                    <span className="sales-category-swatch" style={{ background: categoryColors[index] }} />
                    <span>{category}<small>{dollars(sales)}</small></span>
                    <strong>{percentage.format(sales / data.sales)}</strong>
                  </li>
                ))}
              </ul>
            </div>
          </SalesChart>
          <SalesChart title="Average sale by quantity" description="Each point is the average per row for a given number of units.">
            <SalesPlot title="Scatter plot of average sale by number of units" points={quantityPoints} ticks={[0, 600, 1200, 1800, 2400]} />
            <details className="sales-chart-data">
              <summary>Values by quantity</summary>
              <ul>{quantityPoints.map(({ label, value, detail }) => <li key={label}><span>{label} ({detail})</span><strong>{decimalDollars(value)}</strong></li>)}</ul>
            </details>
          </SalesChart>
        </div>
        <p className="sales-source-note">
          Sales and units include all shipping statuses, including returned rows.
          Sales use the workbook’s recorded Total Price and exclude the separate Shipping Fee column.
        </p>
      </section>
    </DashboardWorkspace>
  )
}
