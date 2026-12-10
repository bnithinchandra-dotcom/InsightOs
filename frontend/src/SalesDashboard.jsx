import { useState } from 'react'
import DashboardWorkspace from './DashboardWorkspace'
import SalesCategoryPie from './SalesCategoryPie'
import { DEFAULT_SALES_CHART_ORDER } from './dashboardDesign'
import data from './sales-dashboard-example.json'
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

function SalesChart({ id, title, description, children }) {
  return (
    <article className="sales-chart" data-chart-id={id}>
      <h3>{title}</h3>
      <p>{description}</p>
      {children}
    </article>
  )
}

function SalesHistogram({ title, bins, labels }) {
  const width = 480
  const height = 200
  const left = 48
  const right = width - 24
  const top = 16
  const bottom = height - 34
  const maxCount = Math.max(1, ...bins.map(({ count }) => count))
  const slot = (right - left) / bins.length
  return (
    <svg className="sales-plot" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`Histogram of ${title}`}>
      <title>{title}</title>
      <line className="sales-gridline" x1={left} x2={right} y1={bottom} y2={bottom} />
      {bins.map(({ label, count }, index) => {
        const barHeight = (bottom - top) * count / maxCount
        const x = left + index * slot + 6
        return (
          <g key={label}>
            <rect className="sales-histogram-bar" x={x} y={bottom - barHeight} width={Math.max(1, slot - 12)} height={barHeight} />
            <text x={x + (slot - 12) / 2} y={bottom - barHeight - 5} textAnchor="middle">{count}</text>
            <text x={x + (slot - 12) / 2} y={height - 8} textAnchor="middle">{labels?.[index] ?? label}</text>
          </g>
        )
      })}
    </svg>
  )
}

export default function SalesDashboard({ accountId }) {
  const storageKey = salesPresentationKey(accountId)
  const [presentation, setPresentation] = useState(() => readSalesPresentation(accountId))
  const title = presentation.title ?? 'Sales overview'

  function changePresentation(patch) {
    const next = { ...presentation, ...patch }
    window.localStorage.setItem(storageKey, JSON.stringify(next))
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
  const cumulativePoints = data.monthlySales.map(([month], index) => ({
    label: monthLabel.format(new Date(`${month}-01`)),
    axisLabel: monthLabel.format(new Date(`${month}-01`)),
    value: data.monthlySales.slice(0, index + 1).reduce((total, [, amount]) => total + amount, 0),
  }))
  const monthlySalesValues = data.monthlySales.map(([, value]) => value)
  const minimumMonthlySales = Math.min(...monthlySalesValues)
  const histogramWidth = (Math.max(...monthlySalesValues) - minimumMonthlySales) / 2 || 1
  const monthlySalesBins = Array.from({ length: 2 }, (_, index) => {
    const start = minimumMonthlySales + index * histogramWidth
    const end = index === 1 ? Math.max(...monthlySalesValues) : start + histogramWidth
    return {
      label: `${dollars(start)}–${dollars(end)}`,
      count: monthlySalesValues.filter((value) => (
        index === 1 ? value >= start && value <= end : value >= start && value < end
      )).length,
    }
  })
  const chartTitles = presentation.chart_titles ?? {}
  const chartLabels = presentation.chart_labels ?? {}
  const chartTitle = (id, fallback) => chartTitles[id] ?? fallback
  const labeledPoints = (id, points) => (
    chartLabels[id] ? points.map((point, index) => ({ ...point, axisLabel: chartLabels[id][index] })) : points
  )
  const categorySales = data.categorySales ?? []
  const categoryStops = categorySales.map(([, sales], index) => {
    const earlierSales = categorySales.slice(0, index).reduce((total, [, value]) => total + value, 0)
    const start = earlierSales / data.sales * 100
    const end = (earlierSales + sales) / data.sales * 100
    return `${categoryColors[index]} ${start}% ${end}%`
  })
  const chartCards = {
    'monthly-sales': (
      <SalesChart id="monthly-sales" title={chartTitle('monthly-sales', 'Monthly sales')} description="January 2025 is a partial month.">
        <SalesPlot title={`${chartTitle('monthly-sales', 'Monthly sales')} line chart`} points={labeledPoints('monthly-sales', monthlyPoints)} ticks={[0, 400, 800, 1200, 1600]} line />
        <details className="sales-chart-data">
          <summary>Monthly values</summary>
          <ul>{monthlyPoints.map(({ label, value, partial }) => <li key={label}><span>{label}{partial && ' (partial)'}</span><strong>{dollars(value)}</strong></li>)}</ul>
        </details>
      </SalesChart>
    ),
    'sales-by-region': (
      <SalesChart id="sales-by-region" title={chartTitle('sales-by-region', 'Sales by region')} description="Unknown includes rows without a named region.">
        <ul className="sales-region-list" aria-label="Bar chart of recorded sales by region">
          {data.regionalSales.map(([region, sales], index) => (
            <li key={region}>
              <span>{chartLabels['sales-by-region']?.[index] ?? region}</span>
              <span className="sales-bar-track" aria-hidden="true"><span style={{ width: `${sales / data.regionalSales[0][1] * 100}%` }} /></span>
              <strong>{dollars(sales)}</strong>
            </li>
          ))}
        </ul>
      </SalesChart>
    ),
    'category-mix': (
      <SalesChart id="category-mix" title={chartTitle('category-mix', 'Sales mix by category')} description="Share of recorded sales.">
        {presentation.chart_types?.['category-mix'] === 'pie' ? (
          <SalesCategoryPie
            entries={categorySales.map(([category, value], index) => ({
              id: category,
              label: chartLabels['category-mix']?.[index] ?? category,
              value,
              color: categoryColors[index],
            }))}
            formatValue={dollars}
            formatShare={percentage.format}
          />
        ) : (
          <div className="sales-category-layout">
            <div className="sales-donut" role="img" aria-label="Donut chart of recorded sales by category" style={{ background: `conic-gradient(${categoryStops.join(', ')})` }} />
            <ul className="sales-category-legend">
              {categorySales.map(([category, sales], index) => (
                <li key={category}>
                  <span className="sales-category-swatch" style={{ background: categoryColors[index] }} />
                  <span>{chartLabels['category-mix']?.[index] ?? category}<small>{dollars(sales)}</small></span>
                  <strong>{percentage.format(sales / data.sales)}</strong>
                </li>
              ))}
            </ul>
          </div>
        )}
      </SalesChart>
    ),
    'average-sale-by-quantity': (
      <SalesChart id="average-sale-by-quantity" title={chartTitle('average-sale-by-quantity', 'Average sale by quantity')} description="Each point is the average per row for a given number of units.">
        <SalesPlot title={`${chartTitle('average-sale-by-quantity', 'Average sale by quantity')} scatter plot`} points={labeledPoints('average-sale-by-quantity', quantityPoints)} ticks={[0, 600, 1200, 1800, 2400]} />
        <details className="sales-chart-data">
          <summary>Values by quantity</summary>
          <ul>{quantityPoints.map(({ label, value, detail }, index) => <li key={label}><span>{chartLabels['average-sale-by-quantity']?.[index] ?? label} ({detail})</span><strong>{decimalDollars(value)}</strong></li>)}</ul>
        </details>
      </SalesChart>
    ),
    'cumulative-sales': (
      <SalesChart id="cumulative-sales" title={chartTitle('cumulative-sales', 'Cumulative sales')} description="Running total of recorded sales by month.">
        <SalesPlot title={`${chartTitle('cumulative-sales', 'Cumulative sales')} line chart`} points={labeledPoints('cumulative-sales', cumulativePoints)} ticks={[0, 1500, 3000, 4500, 6000]} line />
      </SalesChart>
    ),
    'monthly-sales-histogram': (
      <SalesChart id="monthly-sales-histogram" title={chartTitle('monthly-sales-histogram', 'Monthly sales distribution')} description="Distribution of the four monthly sales totals.">
        <SalesHistogram title={chartTitle('monthly-sales-histogram', 'monthly sales')} bins={monthlySalesBins} labels={chartLabels['monthly-sales-histogram']} />
      </SalesChart>
    ),
  }
  const chartOrder = presentation.chart_order ?? DEFAULT_SALES_CHART_ORDER

  return (
    <DashboardWorkspace
      title={title}
      presentation={presentation}
      design={presentation}
      snapshot={salesTable}
      evidence={data}
      onPresentationChange={changePresentation}
      onDesignChange={changePresentation}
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
        <div className="sales-charts" data-layout={presentation.chart_layout ?? 'grid'}>
          {chartOrder.map((id) => chartCards[id] && <div className="sales-chart-slot" key={id}>{chartCards[id]}</div>)}
        </div>
        <p className="sales-source-note">
          Sales and units include all shipping statuses, including returned rows.
          Sales use the workbook’s recorded Total Price and exclude the separate Shipping Fee column.
        </p>
      </section>
    </DashboardWorkspace>
  )
}
