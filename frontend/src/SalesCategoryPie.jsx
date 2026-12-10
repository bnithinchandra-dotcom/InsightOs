function pointAt(turn) {
  const angle = 2 * Math.PI * turn - Math.PI / 2
  return `${80 + 78 * Math.cos(angle)} ${80 + 78 * Math.sin(angle)}`
}

function calculateSlices(entries) {
  const total = entries.reduce((sum, { value }) => (
    Number.isFinite(value) && value > 0 ? sum + value : sum
  ), 0)
  let start = 0
  const slices = []
  for (const entry of entries) {
    const { value } = entry
    const share = total > 0 && Number.isFinite(value) && value >= 0 ? value / total : null
    const end = start + (share ?? 0)
    const path = share > 0 && share < 1
      ? `M 80 80 L ${pointAt(start)} A 78 78 0 ${share > 0.5 ? 1 : 0} 1 ${pointAt(end)} Z`
      : null
    start = end
    slices.push({ ...entry, share, path })
  }
  return { total, slices }
}

export default function SalesCategoryPie({ entries, formatValue, formatShare }) {
  const { total, slices } = calculateSlices(entries)
  return (
    <div className="sales-category-layout">
      {total > 0 ? (
        <svg className="sales-pie" viewBox="0 0 160 160" role="img" aria-label="Pie chart of recorded sales by category">
          {slices.filter(({ share }) => share > 0).map(({ id, label, value, color, share, path }) => (
            <g key={id} fill={color}>
              <title>{label}: {formatValue(value)} ({formatShare(share)})</title>
              {path ? <path d={path} /> : <circle cx="80" cy="80" r="78" />}
            </g>
          ))}
        </svg>
      ) : <p>No positive sales to plot.</p>}
      <ul className="sales-category-legend" aria-label="Sales by category legend">
        {slices.map(({ id, label, value, color, share }) => (
          <li key={id}>
            <span className="sales-category-swatch" aria-hidden="true" style={share > 0 ? { background: color } : undefined} />
            <span>{label}<small>{Number.isFinite(value) ? formatValue(value) : 'No data'}</small></span>
            <strong>{share === null ? '—' : formatShare(share)}</strong>
          </li>
        ))}
      </ul>
    </div>
  )
}
