import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  deleteDashboard,
  generateAnalyticsReport,
  getDashboardQuota,
  getAnalyticsWorkflowResult,
  getDashboard,
  getDashboards,
  getMonthlyForecast,
  updateDashboardPresentation,
} from './api'
import DashboardWorkspace from './DashboardWorkspace'
import { readSalesPresentation } from './salesDashboardPresentation'

const palette = ['var(--dashboard-chart-color, #2563eb)', '#14815c', '#b46b14', '#c64b53', '#087f9b', '#7952aa', '#a5447c', '#67822b']
const sectionOrder = [
  { id: 'trends', title: 'Core trends and comparisons' },
  { id: 'composition', title: 'Composition, flows and geography' },
  { id: 'distribution', title: 'Distributions' },
]

function dashboardChartSection(chart) {
  const type = chart.chart_type?.toLowerCase()
  if (type === 'line' || type === 'combo') return 'trends'
  if (['pie', 'donut', 'treemap', 'funnel', 'map', 'choropleth', 'heatmap'].includes(type)) return 'composition'
  if (type === 'histogram') return 'distribution'
  return 'trends'
}

function DashboardChartSections({ charts, layout = [] }) {
  const grouped = new Map(sectionOrder.map(({ id }) => [id, []]))
  charts.forEach((chart, index) => {
    const section = dashboardChartSection(chart)
    grouped.get(section).push({ chart, index })
  })

  return sectionOrder.map(({ id, title }) => {
    const items = grouped.get(id)
    if (!items.length) return null
    return (
      <section className="dashboard-report-section" aria-label={title} key={id}>
        <h3>{title}</h3>
        <div className={`dashboard-section-chart-grid ${layout.length ? 'has-saved-layout' : ''}`}>
          {items.map(({ chart, index }) => {
            const position = layout.find((item) => item.chart_index === index)
            return (
              <div
                key={`${chart.title}-${chart.chart_type}`}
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
      </section>
    )
  })
}

function DashboardDetailTable({ charts }) {
  const rows = charts.flatMap((chart) => {
    const chartRows = []
    if (Array.isArray(chart.data?.points)) {
      for (const point of chart.data.points) {
        if (typeof point.x === 'number' && typeof point.y === 'number' && Number.isFinite(point.x) && Number.isFinite(point.y)) {
          chartRows.push({ chart: chart.title, category: String(point.x), series: point.series ?? 'All', value: point.y })
        }
      }
    } else {
      for (const series of chart.data?.series ?? []) {
        for (const [index, value] of (series.values ?? []).entries()) {
          if (typeof value === 'number' && Number.isFinite(value)) {
            chartRows.push({
              chart: chart.title,
              category: chart.data.labels?.[index] ?? String(index + 1),
              series: series.name,
              value,
            })
          }
        }
      }
    }
    const maxMagnitude = Math.max(0, ...chartRows.map(({ value }) => Math.abs(value)))
    return chartRows.map((row) => ({
      ...row,
      fill: maxMagnitude ? Math.abs(row.value) / maxMagnitude * 100 : 0,
    }))
  }).slice(0, 60)

  if (!rows.length) return null
  return (
    <section className="dashboard-report-section" aria-label="Detailed chart values">
      <h3>Detailed values</h3>
      <p className="muted">Aggregated values behind the charts. Open the source dataset to inspect individual records.</p>
      <div className="dashboard-details-table-wrap">
        <table className="dashboard-details-table" aria-label="Aggregated chart data">
          <thead>
            <tr><th>Visualization</th><th>Category</th><th>Series</th><th>Value</th></tr>
          </thead>
          <tbody>
            {rows.map((row, index) => (
              <tr key={`${row.chart}-${row.category}-${row.series}-${index}`}>
                <th scope="row">{row.chart}</th>
                <td>{row.category}</td>
                <td>{row.series}</td>
                <td className="dashboard-details-value" style={{ '--value-fill': `${row.fill}%` }}>
                  {row.value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function MetricCard({ metric }) {
  const values = Array.isArray(metric.sparkline)
    ? metric.sparkline.filter((value) => typeof value === 'number' && Number.isFinite(value))
    : []
  const points = values.map((value, index) => (
    `${values.length < 2 ? 0 : (index / (values.length - 1)) * 100},${30 - (
      (value - Math.min(...values)) / (Math.max(...values) - Math.min(...values) || 1)
    ) * 24}`
  )).join(' ')
  const comparison = typeof metric.comparison_percent === 'number' && Number.isFinite(metric.comparison_percent)
    ? metric.comparison_percent
    : null
  const target = typeof metric.target_value === 'number' && Number.isFinite(metric.target_value) && metric.target_value > 0
    ? metric.target_value
    : null
  const progress = target !== null && typeof metric.progress_percent === 'number' && Number.isFinite(metric.progress_percent)
    ? metric.progress_percent
    : null

  return (
    <div>
      <dt>{metric.label}</dt>
      <dd>{metric.value.toLocaleString(undefined, { maximumFractionDigits: 2 })}</dd>
      {comparison !== null && (
        <dd className="dashboard-kpi-comparison">
          {`${comparison > 0 ? '+' : ''}${comparison.toFixed(1)}% ${metric.comparison_label ?? 'vs previous period'}`}
        </dd>
      )}
      {target !== null && progress !== null && (
        <dd className="dashboard-kpi-progress">
          <progress aria-label={metric.label} max={target} value={Math.min(target, Math.max(0, metric.value))} />
          <span>{progress.toFixed(1)}% of {target.toLocaleString()} target</span>
        </dd>
      )}
      {points && (
        <dd>
          <svg className="dashboard-kpi-sparkline" viewBox="0 0 100 32" role="img" aria-label={`${metric.label} recent trend`}>
            <polyline points={points} />
          </svg>
        </dd>
      )}
    </div>
  )
}

function dashboardSources(definition) {
  const all = [
    ...(definition?.analysis_request?.sources ?? []),
    ...(definition?.analytics_components ?? []).flatMap((component) => component.source_references ?? []),
    ...(definition?.forecast_components ?? []),
    ...(definition?.automatic_snapshot ? [definition.automatic_snapshot.provenance] : []),
  ]
  const sources = new Map()
  for (const { dataset_id, file_id, table_index } of all) {
    if (Number.isInteger(dataset_id) && Number.isInteger(file_id)) {
      const table = table_index ?? 0
      sources.set(`${dataset_id}/${file_id}/${table}`, { dataset_id, file_id, table_index: table })
    }
  }
  return [...sources.values()]
}

function dashboardEvidence(report, forecasts, analyses) {
  const charts = [
    ...(report?.charts ?? []),
    ...forecasts.flatMap(({ result }) => result?.chart ? [result.chart] : []),
    ...analyses.flatMap(({ result }) => result?.result.charts ?? []),
  ]
  return {
    charts: charts.slice(0, 8).map(({ title, chart_type, x_field, y_field, data }) => ({
      title,
      chart_type,
      x_field,
      y_field,
      labels_sample: data?.labels?.slice(0, 8),
      series_sample: data?.series?.slice(0, 2).map(({ name, values }) => ({ name, values: values?.slice(0, 8) })),
    })),
    findings: [
      ...(report?.findings ?? []),
      ...analyses.flatMap(({ result }) => result?.result.findings ?? []),
    ].slice(0, 6).map(({ statement }) => statement),
  }
}

function chartPoints(chart) {
  if (chart.chart_type === 'scatter') {
    const points = chart.data?.points ?? []
    if (!points.length) return null
    const minX = Math.min(...points.map((point) => point.x))
    const maxX = Math.max(...points.map((point) => point.x))
    const minY = Math.min(...points.map((point) => point.y))
    const maxY = Math.max(...points.map((point) => point.y))
    const x = (value) => 36 + ((value - minX) / (maxX - minX || 1)) * 580
    const y = (value) => 190 - ((value - minY) / (maxY - minY || 1)) * 160
    return (
      <svg className="dashboard-chart-svg" viewBox="0 0 640 220" role="img" aria-label={chart.title}>
        <title>{chart.title}</title>
        <line x1="36" y1="190" x2="616" y2="190" />
        <line x1="36" y1="20" x2="36" y2="190" />
        {points.map((point, index) => (
          <circle key={`${point.x}-${point.y}-${index}`} cx={x(point.x)} cy={y(point.y)} r="4" fill={palette[0]} />
        ))}
      </svg>
    )
  }

  const labels = chart.data?.labels ?? []
  const series = chart.data?.series ?? []
  if (!labels.length || !series.length) return null
  if (chart.chart_type === 'pie' || chart.chart_type === 'donut') {
    const values = series[0]?.values ?? []
    if (values.some((value) => typeof value !== 'number' || value < 0)) return null
    const total = values.reduce((sum, value) => sum + value, 0)
    if (total <= 0) return null
    let angle = -Math.PI / 2
    const arcs = values.map((value, index) => {
      const end = angle + (value / total) * Math.PI * 2
      const startPoint = [150 + 78 * Math.cos(angle), 105 + 78 * Math.sin(angle)]
      const endPoint = [150 + 78 * Math.cos(end), 105 + 78 * Math.sin(end)]
      const path = `M 150 105 L ${startPoint.join(' ')} A 78 78 0 ${end - angle > Math.PI ? 1 : 0} 1 ${endPoint.join(' ')} Z`
      angle = end
      return <path key={labels[index]} d={path} fill={palette[index % palette.length]} />
    })
    return (
      <div className={`dashboard-pie-layout ${chart.chart_type === 'donut' ? 'is-donut' : ''}`}>
        <svg className="dashboard-pie-svg" viewBox="0 0 300 210" role="img" aria-label={chart.title}>
          <title>{chart.title}</title>{arcs}
          {chart.chart_type === 'donut' && (
            <>
              <circle cx="150" cy="105" r="48" fill="var(--surface-muted)" />
              <text className="dashboard-donut-total" x="150" y="109" textAnchor="middle">
                {total.toLocaleString(undefined, { maximumFractionDigits: 1 })}
              </text>
            </>
          )}
        </svg>
        <ul className="dashboard-chart-legend">
          {labels.map((label, index) => (
            <li key={`${label}-${index}`}><span style={{ backgroundColor: palette[index % palette.length] }} />{label}: {values[index]}</li>
          ))}
        </ul>
      </div>
    )
  }

  const values = series.flatMap((item) => (item.values ?? []).filter((value) => typeof value === 'number' && Number.isFinite(value)))
  if (chart.chart_type === 'horizontal_bar') {
    const numericValues = series[0]?.values ?? []
    const low = Math.min(0, ...numericValues.filter((value) => typeof value === 'number'))
    const high = Math.max(0, ...numericValues.filter((value) => typeof value === 'number'))
    const span = high - low || 1
    const plotStart = 170
    const plotWidth = 390
    const zeroX = plotStart + ((0 - low) / span) * plotWidth
    const rowHeight = 32
    const height = Math.max(80, 36 + labels.length * rowHeight)
    return (
      <svg className="dashboard-chart-svg dashboard-horizontal-bar-svg" viewBox={`0 0 640 ${height}`} role="img" aria-label={chart.title}>
        <title>{chart.title}</title>
        <line x1={zeroX} y1="8" x2={zeroX} y2={height - 8} />
        {labels.map((label, index) => {
          const value = numericValues[index]
          if (typeof value !== 'number') return null
          const endX = plotStart + ((value - low) / span) * plotWidth
          const y = 12 + index * rowHeight
          return (
            <g key={`${label}-${index}`}>
              <text x="160" y={y + 14} textAnchor="end">{label.slice(0, 22)}</text>
              <rect x={Math.min(zeroX, endX)} y={y} width={Math.max(1, Math.abs(endX - zeroX))} height="20" fill={palette[0]} />
              <text x="572" y={y + 14}>{value.toLocaleString(undefined, { maximumFractionDigits: 2 })}</text>
            </g>
          )
        })}
      </svg>
    )
  }
  if (chart.chart_type === 'heatmap') {
    if (!values.length) return null
    const low = Math.min(...values)
    const high = Math.max(...values)
    const rowHeight = 32
    const columnWidth = Math.min(100, 440 / labels.length)
    const height = 48 + series.length * rowHeight
    return (
      <svg className="dashboard-chart-svg dashboard-heatmap-svg" viewBox={`0 0 640 ${height}`} role="img" aria-label={chart.title}>
        <title>{chart.title}</title>
        {labels.map((label, index) => (
          <text key={`${label}-${index}`} x={170 + index * columnWidth + columnWidth / 2} y="32" textAnchor="middle">
            {label.slice(0, 12)}
          </text>
        ))}
        {series.map((item, rowIndex) => (
          <g key={item.name}>
            <text x="160" y={58 + rowIndex * rowHeight} textAnchor="end">{item.name.slice(0, 18)}</text>
            {labels.map((label, columnIndex) => {
              const value = item.values?.[columnIndex]
              if (typeof value !== 'number' || !Number.isFinite(value)) return null
              const ratio = high === low ? 1 : (value - low) / (high - low)
              return (
                <g key={`${label}-${columnIndex}`}>
                  <rect
                    x={170 + columnIndex * columnWidth}
                    y={40 + rowIndex * rowHeight}
                    width={columnWidth - 2}
                    height={rowHeight - 2}
                    fill={`hsl(215 72% ${94 - ratio * 46}%)`}
                  />
                  <title>{`${item.name}, ${label}: ${value.toLocaleString()}`}</title>
                </g>
              )
            })}
          </g>
        ))}
      </svg>
    )
  }
  if (chart.chart_type === 'combo') {
    const barSeries = series.filter((item) => item.display_type === 'bar')
    const lineSeries = series.filter((item) => item.display_type === 'line')
    if (!barSeries.length || !lineSeries.length) return null
    const numericValues = (items) => items.flatMap((item) => (
      (item.values ?? []).filter((value) => typeof value === 'number' && Number.isFinite(value))
    ))
    const barValues = numericValues(barSeries)
    const lineValues = numericValues(lineSeries)
    if (!barValues.length || !lineValues.length) return null
    const scaleY = (value, values) => {
      const low = Math.min(0, ...values)
      const high = Math.max(0, ...values)
      return 190 - ((value - low) / (high - low || 1)) * 150
    }
    const plotWidth = 540
    const groupWidth = plotWidth / labels.length
    const barWidth = groupWidth / barSeries.length
    const lineX = (index) => 50 + groupWidth * index + groupWidth / 2
    return (
      <>
        <svg className="dashboard-chart-svg dashboard-combo-svg" viewBox="0 0 640 220" role="img" aria-label={chart.title}>
          <title>{chart.title}</title>
          <text x="50" y="16">{barSeries[0].name}</text>
          <text x="590" y="16" textAnchor="end">{lineSeries[0].name}</text>
          <line x1="48" y1="30" x2="48" y2="192" />
          <line x1="592" y1="30" x2="592" y2="192" />
          <line x1="48" y1="192" x2="592" y2="192" />
          {barSeries.flatMap((item, seriesIndex) => (item.values ?? []).map((value, index) => {
            if (typeof value !== 'number' || !Number.isFinite(value)) return null
            const zeroY = scaleY(0, barValues)
            const valueY = scaleY(value, barValues)
            return (
              <rect
                key={`${item.name}-${index}`}
                x={50 + groupWidth * index + barWidth * seriesIndex + 3}
                y={Math.min(zeroY, valueY)}
                width={Math.max(2, barWidth - 6)}
                height={Math.max(1, Math.abs(zeroY - valueY))}
                fill={palette[seriesIndex % palette.length]}
              >
                <title>{`${item.name}: ${value.toLocaleString()}`}</title>
              </rect>
            )
          }))}
          {lineSeries.map((item, seriesIndex) => {
            const points = (item.values ?? []).map((value, index) => (
              typeof value === 'number' && Number.isFinite(value)
                ? `${lineX(index)},${scaleY(value, lineValues)}`
                : null
            )).filter(Boolean).join(' ')
            return (
              <g key={item.name}>
                <polyline points={points} fill="none" stroke={palette[(barSeries.length + seriesIndex) % palette.length]} strokeWidth="3" />
                {(item.values ?? []).map((value, index) => (
                  typeof value === 'number' && Number.isFinite(value)
                    ? <circle key={index} cx={lineX(index)} cy={scaleY(value, lineValues)} r="3" fill={palette[(barSeries.length + seriesIndex) % palette.length]} />
                    : null
                ))}
              </g>
            )
          })}
          {labels.map((label, index) => (
            <text key={`${label}-${index}`} x={lineX(index)} y="210" textAnchor="middle">{label.slice(0, 14)}</text>
          ))}
        </svg>
        <ul className="dashboard-chart-legend">
          {[...barSeries, ...lineSeries].map((item, index) => (
            <li key={item.name}>
              <span style={{ backgroundColor: palette[index % palette.length] }} />
              {item.name}
            </li>
          ))}
        </ul>
      </>
    )
  }
  if (!['bar', 'line', 'histogram', 'stacked_bar'].includes(chart.chart_type)) return null

  const positiveTotals = labels.map((_, index) => series.reduce((sum, item) => {
    const value = item.values?.[index]
    return typeof value === 'number' && value > 0 ? sum + value : sum
  }, 0))
  const negativeTotals = labels.map((_, index) => series.reduce((sum, item) => {
    const value = item.values?.[index]
    return typeof value === 'number' && value < 0 ? sum + value : sum
  }, 0))
  const low = Math.min(0, ...(chart.chart_type === 'stacked_bar' ? negativeTotals : values))
  const high = Math.max(0, ...(chart.chart_type === 'stacked_bar' ? positiveTotals : values))
  const span = high - low || 1
  const y = (value) => 190 - ((value - low) / span) * 160
  const baseline = y(0)
  const groupWidth = 580 / labels.length
  const seriesWidth = chart.chart_type === 'stacked_bar' ? groupWidth : groupWidth / series.length
  const xValues = chart.data?.x_values ?? labels
  const dateXValues = chart.chart_type === 'line'
    ? xValues.map((value) => (typeof value === 'number' ? value : Date.parse(value)))
    : labels.map((_label, index) => index)
  const xNumbers = dateXValues.every(Number.isFinite)
    ? dateXValues
    : labels.map((_label, index) => index)
  const minX = Math.min(...xNumbers)
  const maxX = Math.max(...xNumbers)
  const lineX = (index) => 36 + ((xNumbers[index] - minX) / (maxX - minX || 1)) * 580
  const positiveStacks = Array(labels.length).fill(0)
  const negativeStacks = Array(labels.length).fill(0)
  return (
    <>
      <svg className="dashboard-chart-svg" viewBox="0 0 640 220" role="img" aria-label={chart.title}>
        <title>{chart.title}</title>
        <line x1="36" y1={baseline} x2="616" y2={baseline} />
        {chart.chart_type === 'line' ? series.map((item, seriesIndex) => {
          const points = (item.values ?? []).map((value, index) => (
            typeof value === 'number' ? `${lineX(index)},${y(value)}` : null
          )).filter(Boolean).join(' ')
          return <polyline key={item.name} points={points} fill="none" stroke={palette[seriesIndex % palette.length]} strokeWidth="3" />
        }) : series.flatMap((item, seriesIndex) => (item.values ?? []).map((value, index) => {
          if (typeof value !== 'number') return null
          const stacked = chart.chart_type === 'stacked_bar'
          const startValue = stacked
            ? value >= 0
              ? positiveStacks[index]
              : negativeStacks[index]
            : 0
          if (stacked) {
            if (value >= 0) positiveStacks[index] += value
            else negativeStacks[index] += value
          }
          const endValue = stacked ? startValue + value : value
          const x = 36 + groupWidth * index + (stacked ? 0 : seriesWidth * seriesIndex) + 3
          return (
            <rect
              key={`${item.name}-${index}`}
              x={x}
              y={Math.min(y(startValue), y(endValue))}
              width={Math.max(2, seriesWidth - 6)}
              height={Math.max(1, Math.abs(y(startValue) - y(endValue)))}
              fill={palette[seriesIndex % palette.length]}
            />
          )
        }))}
        {labels.map((label, index) => (
          <text key={`${label}-${index}`} x={36 + groupWidth * index + groupWidth / 2} y="210" textAnchor="middle">{label.slice(0, 14)}</text>
        ))}
      </svg>
      {chart.chart_type === 'line' && (
        <ul className="dashboard-chart-legend" aria-label={`${chart.title} series`}>
          {series.map((item, index) => (
            <li key={item.name}>
              <span style={{ backgroundColor: palette[index % palette.length] }} />
              {item.name}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

export function ChartCard({ chart }) {
  return (
    <article className="dashboard-chart-card dashboard-plot-card">
      <header className="dashboard-plot-heading">
        <span className="dashboard-plot-type">{chart.chart_type?.replaceAll('_', ' ')}</span>
        <h3>{chart.title}</h3>
        <p>{[chart.x_field, chart.y_field].filter(Boolean).join(' / ')}</p>
      </header>
      {chartPoints(chart) ?? <p className="muted">No chartable values are available.</p>}
      {chart.warnings?.map((warning) => <p className="dashboard-warning" key={warning}>{warning}</p>)}
    </article>
  )
}

function SavedForecast({ entry }) {
  const { component } = entry
  if (entry.error) {
    return (
      <article className="dashboard-chart-card" role="status">
        <h3>{component.chart_specification?.title ?? 'Saved monthly forecast'}</h3>
        <p className="dashboard-warning">
          This saved forecast is unavailable or stale: {entry.error}
        </p>
        <p className="muted">
          Original run {component.workflow_id} · dataset {component.dataset_id} /
          {' '}file {component.file_id} · source {component.source_fingerprint}
        </p>
      </article>
    )
  }
  const { result, completedAt } = entry
  return (
    <article className="dashboard-chart-card">
      <h3>Original persisted forecast run</h3>
      <p className="muted">
        Persisted run {component.workflow_id} · dataset {component.dataset_id} /
        {' '}file {component.file_id} · source {component.source_fingerprint.slice(0, 12)}
      </p>
      <p className="muted">
        {component.horizon}-month horizon · {component.aggregation} aggregation ·
        {' '}generated {completedAt ?? component.forecast_completed_at ?? 'time unavailable'}
      </p>
      <p className="muted">
        {result.evaluation.method ?? 'Chronological holdout'} ·
        {' '}{result.evaluation.sample_count ?? 'unknown'} evaluation period(s)
        {result.evaluation.period_start && ` (${result.evaluation.period_start}–${result.evaluation.period_end})`}
      </p>
      <p className="muted">
        Measured holdout MAE {result.evaluation.candidate.mae.toFixed(2)} vs
        {' '}{result.evaluation.baseline_name} baseline MAE
        {' '}{result.evaluation.baseline.mae.toFixed(2)} · RMSE
        {' '}{result.evaluation.candidate.rmse.toFixed(2)} · WAPE
        {' '}{!Number.isFinite(result.evaluation.candidate.wape)
          ? `unavailable${result.evaluation.candidate.wape_reason
            ? `: ${result.evaluation.candidate.wape_reason}`
            : ''}`
          : `${result.evaluation.candidate.wape.toFixed(2)}%`}
        {' '}· comparison {result.evaluation.comparison?.outcome ?? 'legacy result; comparison unavailable'}
      </p>
      <p className="muted">
        {result.uncertainty.status === 'available'
          ? 'Empirical rolling-origin error envelope; not a calibrated prediction interval.'
          : `Uncertainty unavailable: ${result.uncertainty.reason}`}
      </p>
      {result.forecast.map((point) => (
        <p className="muted" key={point.period}>
          Forecast {point.period}: {point.predicted.toFixed(2)}
          {point.lower_bound !== null && point.lower_bound !== undefined
            && point.upper_bound !== null && point.upper_bound !== undefined
            ? ` · empirical error envelope ${point.lower_bound.toFixed(2)}–${point.upper_bound.toFixed(2)}`
            : ' · uncertainty bounds unavailable'}
        </p>
      ))}
      {(result.suitability?.findings ?? []).map((finding, index) => (
        <p
          className={finding.severity === 'warning' || finding.severity === 'blocked'
            ? 'dashboard-warning'
            : 'muted'}
          key={`${finding.code}-${index}`}
        >
          {finding.severity}: {finding.message}
        </p>
      ))}
      <ChartCard chart={result.chart} />
    </article>
  )
}

function SavedAnalyticsResult({ entry }) {
  const { component } = entry
  if (entry.error) {
    return (
      <article className="dashboard-chart-card" role="status">
        <h3>Saved analytics output</h3>
        <p className="dashboard-warning">
          This saved analytics result is unavailable or stale: {entry.error}
        </p>
        <p className="muted">
          Original workflow {component.workflow_id} · task {component.task_id}
        </p>
      </article>
    )
  }
  const { result } = entry
  const summary = result.result.summary
  const rowLabel = summary?.joined_row_count !== undefined
    ? `${summary.joined_row_count} joined row(s)`
    : summary?.rows_analyzed !== undefined
      ? `${summary.rows_analyzed} source row(s) analyzed`
      : null
  const groupCount = summary?.group_count
  return (
    <article className="dashboard-chart-card">
      <h3>Original persisted analytics output</h3>
      <p className="muted">
        {result.operation.replaceAll('_', ' ')} · workflow {component.workflow_id} ·
        {' '}task {component.task_id} · workflow status {result.workflow_status} ·
        {' '}completed {result.completed_at ?? 'time unavailable'}
      </p>
      <p className="muted">
        {rowLabel && `${rowLabel} · `}
        {groupCount !== undefined && `${groupCount} result group(s) · `}
        {summary?.findings_count ?? result.result.findings.length} verified finding(s) ·
        {' '}provenance {result.provenance.operation_id}
      </p>
      {result.dependency_task_ids?.length > 0 && (
        <p className="muted">
          Executed after persisted plan task(s): {result.dependency_task_ids.join(', ')}
        </p>
      )}
      {result.result.charts.map((chart) => (
        <ChartCard chart={chart} key={`${chart.title}-${chart.x_field}-${chart.y_field}`} />
      ))}
      {result.result.findings.slice(0, 20).map((finding) => (
        <p className="muted" key={finding.id}>
          {finding.statement}
        </p>
      ))}
      {result.result.findings.length > 20 && (
        <p className="muted">
          Showing 20 of {result.result.findings.length} findings. Open the source workflow for the complete bounded report.
        </p>
      )}
      {result.warnings.map((warning, index) => (
        <p className="dashboard-warning" key={`${warning}-${index}`}>{warning}</p>
      ))}
    </article>
  )
}

function Dashboards({ accountId }) {
  const [dashboards, setDashboards] = useState([])
  const [selectedId, setSelectedId] = useState(() => (
    new URLSearchParams(window.location.hash.split('?')[1] ?? '').get('dashboardId') ?? ''
  ))
  const [report, setReport] = useState(null)
  const [forecastComponents, setForecastComponents] = useState([])
  const [analyticsComponents, setAnalyticsComponents] = useState([])
  const [layout, setLayout] = useState([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [quota, setQuota] = useState(null)
  const [quotaError, setQuotaError] = useState('')
  const [notice, setNotice] = useState('')

  const loadData = useCallback(async (signal) => {
    try {
      const dashboards = await getDashboards(signal)
      if (signal.aborted) return
      const saved = dashboards.filter(({ definition }) => (
        definition?.analysis_request
        || definition?.forecast_components?.length
        || definition?.analytics_components?.length
        || definition?.automatic_snapshot
      ))
      setDashboards(saved)
      setSelectedId((current) => saved.some((dashboard) => dashboard.id === current)
        ? current
        : saved[0]?.id ?? '')
      try {
        const quota = await getDashboardQuota(signal)
        if (!signal.aborted) {
          setQuota(quota)
          setQuotaError('')
        }
      } catch (requestError) {
        if (requestError.name !== 'AbortError' && !signal.aborted) {
          setQuotaError(requestError.message)
        }
      }
    } catch (requestError) {
      if (requestError.name !== 'AbortError') setError(requestError.message)
    } finally {
      if (!signal.aborted) setLoading(false)
    }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    // oxlint-disable-next-line react/set-state-in-effect
    loadData(controller.signal)
    return () => controller.abort()
  }, [loadData])

  const selected = useMemo(
    () => dashboards.find((dashboard) => dashboard.id === selectedId),
    [dashboards, selectedId],
  )
  const savedDashboardId = selected?.id
  const sources = useMemo(() => dashboardSources(selected?.definition), [selected?.definition])

  const loadSavedForecasts = useCallback(async (dashboard, signal) => {
    const components = dashboard.definition?.forecast_components ?? []
    const loaded = await Promise.all(components.map(async (component) => {
      try {
        const run = await getMonthlyForecast(component.workflow_id, signal)
        const result = run.task?.result
        const matchesSavedReference = (
          run.status === 'completed'
          && run.task?.status === 'completed'
          && result
          && result.dataset_id === component.dataset_id
          && result.file_id === component.file_id
          && result.table_index === component.table_index
          && result.source_fingerprint === component.source_fingerprint
          && result.normalized_artifact_sha256 === component.normalized_artifact_sha256
          && result.date_column === component.date_column
          && result.target_column === component.target_column
          && result.aggregation === component.aggregation
          && result.horizon === component.horizon
          && result.result_sha256 === component.result_sha256
          && result.model_artifact_sha256 === component.model_artifact_sha256
          && result.chart?.chart_type === component.chart_specification?.chart_type
          && result.chart?.title === component.chart_specification?.title
          && result.chart?.x_field === component.chart_specification?.x_field
          && result.chart?.y_field === component.chart_specification?.y_field
          && result.chart?.series_field === component.chart_specification?.series_field
          && result.chart?.data?.series?.some((series) => series.name === 'Observed history')
          && result.chart?.data?.series?.some((series) => series.name === 'Forecast')
          && result.evaluation?.candidate
          && result.evaluation?.baseline
        )
        if (!matchesSavedReference) {
          throw new Error('The saved forecast reference does not match its persisted result.')
        }
        return {
          component,
          result,
          completedAt: run.completed_at,
        }
      } catch (requestError) {
        if (requestError.name === 'AbortError') throw requestError
        return { component, error: requestError.message }
      }
    }))
    if (!signal?.aborted) setForecastComponents(loaded)
    return loaded
  }, [])

  const loadSavedAnalytics = useCallback(async (dashboard, signal) => {
    const components = dashboard.definition?.analytics_components ?? []
    const loaded = await Promise.all(components.map(async (component) => {
      try {
        const result = await getAnalyticsWorkflowResult(
          component.workflow_id,
          component.task_id,
          signal,
        )
        const sameSourceReferences = (
          Array.isArray(component.source_references)
          && Array.isArray(result.source_references)
          && component.source_references.length === result.source_references.length
          && component.source_references.every((savedSource) => (
            result.source_references.some((currentSource) => (
              currentSource.alias === savedSource.alias
              && currentSource.dataset_id === savedSource.dataset_id
              && currentSource.file_id === savedSource.file_id
              && currentSource.table_index === savedSource.table_index
              && currentSource.source_fingerprint === savedSource.source_fingerprint
              && currentSource.normalized_artifact_sha256
                === savedSource.normalized_artifact_sha256
            ))
          ))
        )
        if (
          result.workflow_id !== component.workflow_id
          || result.task_id !== component.task_id
          || result.operation !== component.operation
          || result.result_sha256 !== component.result_sha256
          || !sameSourceReferences
          || !result.provenance
          || !Array.isArray(result.result?.charts)
          || !Array.isArray(result.result?.findings)
        ) {
          throw new Error('The saved analytics reference does not match its verified workflow result.')
        }
        return { component, result }
      } catch (requestError) {
        if (requestError.name === 'AbortError') throw requestError
        return { component, error: requestError.message }
      }
    }))
    if (!signal?.aborted) setAnalyticsComponents(loaded)
    return loaded
  }, [])

  useEffect(() => {
    if (!savedDashboardId) return undefined
    const controller = new AbortController()
    getDashboard(savedDashboardId, controller.signal)
      .then((dashboard) => Promise.all([
        loadSavedForecasts(dashboard, controller.signal),
        loadSavedAnalytics(dashboard, controller.signal),
      ]))
      .catch((requestError) => {
        if (requestError.name !== 'AbortError') setError(requestError.message)
      })
    return () => controller.abort()
  }, [loadSavedAnalytics, loadSavedForecasts, savedDashboardId])

  function selectDashboard(id) {
    if (id === selectedId) return
    setSelectedId(id)
    setReport(null)
    setForecastComponents([])
    setAnalyticsComponents([])
    setLayout([])
    setError('')
    setNotice('')
  }

  async function changePresentation(patch) {
    const dashboard = await updateDashboardPresentation(savedDashboardId, patch)
    setDashboards((current) => current.map((item) => item.id === dashboard.id ? dashboard : item))
  }

  async function refreshDashboard(dashboard = selected) {
    if (!dashboard) return
    setBusy(true)
    setError('')
    setNotice('')
    setReport(null)
    try {
      const definition = await getDashboard(dashboard.id)
      const { analysis_request: analysis, chart_requests: charts } = definition.definition
      setLayout(definition.definition.layout ?? [])
      await Promise.all([
        loadSavedForecasts(definition),
        loadSavedAnalytics(definition),
      ])
      if (analysis) {
        setReport(await generateAnalyticsReport({ ...analysis, charts }))
        setNotice(
          'Dashboard report refreshed from current source data. Saved workflow results and forecasts were revalidated and reloaded without recomputation or retraining.',
        )
      } else {
        setReport(null)
        setNotice('Saved workflow results and forecasts were revalidated and reloaded without recomputation or retraining.')
      }
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  async function handleDelete() {
    if (!selected) return
    setBusy(true)
    setError('')
    try {
      await deleteDashboard(selected.id)
      const remaining = dashboards.filter((dashboard) => dashboard.id !== selected.id)
      setDashboards(remaining)
      setSelectedId(remaining[0]?.id ?? '')
      setReport(null)
      setForecastComponents([])
      setAnalyticsComponents([])
      setLayout([])
      setNotice('Dashboard deleted.')
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="dashboard-workspace">
      <section className="panel dashboard-panel">
        <h2>Generated dashboards</h2>
        {quota && (
          <p className="muted" role="status">
            {Number.isFinite(quota.remaining) && Number.isFinite(quota.limit)
              ? `${quota.remaining} of ${quota.limit} dashboard generations available${Number.isFinite(quota.window_days)
                ? ` in this rolling ${quota.window_days}-day period.`
                : '.'}`
              : 'Dashboard quota status unavailable.'}
            {quota.next_reset_at && ` Next slot: ${new Date(quota.next_reset_at).toLocaleString()}.`}
            {quota.reserved > 0 && ' A generation is currently in progress.'}
          </p>
        )}
        {quotaError && <p className="dashboard-error" role="alert">Dashboard quota status unavailable: {quotaError}</p>}
        {loading && <p className="muted" role="status">Loading saved dashboards?</p>}
        <ul className="dashboard-library">
          {dashboards.map((dashboard) => (
            <li key={dashboard.id}>
              <button
                className="dashboard-library-item"
                type="button"
                aria-pressed={dashboard.id === selectedId}
                disabled={busy}
                onClick={() => selectDashboard(dashboard.id)}
              >
                <strong>{dashboard.title}</strong>
                {dashboard.description && <span>{dashboard.description}</span>}
              </button>
            </li>
          ))}
          <li>
            <a className="dashboard-library-item" href="#sales-dashboard">
              <strong>{readSalesPresentation(accountId).title ?? 'Sales Dashboard'}</strong>
              <span>Synthetic sales example</span>
            </a>
          </li>
        </ul>
      </section>
      {(selected || notice || error) && <section className="panel dashboard-panel" aria-label="Selected dashboard">
        {selected && <h2>{selected.title}</h2>}
        {selected && (
          <div className="dashboard-actions">
            <button className="button button-secondary" type="button" onClick={() => refreshDashboard()} disabled={busy}>
              {busy
                ? 'Refreshing…'
                : selected.definition?.analysis_request
                  ? 'Refresh report'
                  : 'Reload saved results'}
            </button>
            <button className="button button-secondary" type="button" onClick={handleDelete} disabled={busy}>Delete</button>
          </div>
        )}
        {notice && <p className="dashboard-notice" role="status">{notice}</p>}
        {error && <p className="dashboard-error" role="alert">{error}</p>}
        {selected && <DashboardWorkspace
          key={selected.id}
          title={selected.title}
          presentation={selected.definition?.presentation}
          sources={sources}
          evidence={dashboardEvidence(report ?? selected.definition?.automatic_snapshot, forecastComponents, analyticsComponents)}
          exportReady={!busy && Boolean(selected.definition?.automatic_snapshot || report
            || forecastComponents.some(({ result }) => result)
            || analyticsComponents.some(({ result }) => result))
            && (!selected.definition?.analysis_request || Boolean(report))
            && forecastComponents.length === (selected.definition?.forecast_components?.length ?? 0)
            && analyticsComponents.length === (selected.definition?.analytics_components?.length ?? 0)}
          onPresentationChange={changePresentation}
          onOpen={() => {
            if (selected.definition?.analysis_request && !report && !busy) refreshDashboard()
          }}
        >
          {selected.definition?.automatic_snapshot && (
            <section className="dashboard-report" aria-label="Dataset dashboard">
              <p className="muted">{selected.definition.automatic_snapshot.summary}</p>
              <section className="dashboard-report-section" aria-label="Top summary metrics">
                <h3>Overview</h3>
                <dl className="canvas-metrics dashboard-kpi-grid" aria-label="Dashboard measurements">
                  {selected.definition.automatic_snapshot.metrics.map((metric) => (
                    <MetricCard key={metric.label} metric={metric} />
                  ))}
                </dl>
              </section>
              <DashboardChartSections charts={selected.definition.automatic_snapshot.charts} />
              <DashboardDetailTable charts={selected.definition.automatic_snapshot.charts} />
            </section>
          )}
          {report && (
            <div className="dashboard-report">
              <p className="muted">
                {report.summary.joined_row_count} joined rows · {report.summary.group_count} groups ·
                {' '}{report.summary.findings_count} measured findings · provenance {report.provenance.operation_id.slice(0, 12)}
              </p>
              <p className="muted">Computed findings are factual measurements; no causal interpretation is generated.</p>
              {report.warnings.map((warning, index) => <p className="dashboard-warning" key={`${warning}-${index}`}>{warning}</p>)}
              <DashboardChartSections charts={report.charts} layout={layout} />
              <DashboardDetailTable charts={report.charts} />
              <ul className="dashboard-findings">
                {report.findings.map((finding) => (
                  <li key={finding.id}>
                    <strong>{finding.statement}</strong>
                    <span>{finding.supporting_metric.valid_count} valid of {finding.supporting_metric.group_row_count} rows · sources {finding.source_references.map((source) => `${source.dataset_id}/${source.file_id}`).join(', ')}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {forecastComponents.length > 0 && (
            <section className="dashboard-report">
              <h3>Saved forecasts · original persisted runs</h3>
              <div className="dashboard-chart-grid">
                {forecastComponents.map((entry) => (
                  <SavedForecast key={entry.component.workflow_id} entry={entry} />
                ))}
              </div>
            </section>
          )}
          {analyticsComponents.length > 0 && (
            <section className="dashboard-report">
              <h3>Saved analytics outputs · original workflows</h3>
              <div className="dashboard-chart-grid">
                {analyticsComponents.map((entry) => (
                  <SavedAnalyticsResult
                    entry={entry}
                    key={`${entry.component.workflow_id}-${entry.component.task_id}`}
                  />
                ))}
              </div>
            </section>
          )}
        </DashboardWorkspace>}
      </section>}
    </div>
  )
}

export default Dashboards
