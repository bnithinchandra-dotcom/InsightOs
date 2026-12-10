export const DEFAULT_SALES_CHART_ORDER = [
  'monthly-sales',
  'sales-by-region',
  'category-mix',
  'average-sale-by-quantity',
]

export const SALES_CHART_CATALOG = [
  { id: 'monthly-sales', title: 'Monthly sales', aliases: ['sales by month'], type: 'line', labelCount: 4 },
  { id: 'sales-by-region', title: 'Sales by region', aliases: ['regional sales'], type: 'bar', labelCount: 3 },
  { id: 'category-mix', title: 'Sales mix by category', aliases: ['category sales'], type: 'donut', alternateTypes: ['pie'], labelCount: 3 },
  { id: 'average-sale-by-quantity', title: 'Average sale by quantity', aliases: ['average sale per quantity'], type: 'scatter', labelCount: 3 },
  { id: 'cumulative-sales', title: 'Cumulative sales', aliases: ['running sales total', 'cumulative monthly sales'], type: 'line', labelCount: 4 },
  { id: 'monthly-sales-histogram', title: 'Monthly sales distribution', aliases: ['monthly sales histogram'], sourceAliases: ['monthly sales'], type: 'histogram', labelCount: 2 },
]

const chartIds = new Set(SALES_CHART_CATALOG.map(({ id }) => id))
const chartById = new Map(SALES_CHART_CATALOG.map((chart) => [chart.id, chart]))
const layouts = new Set(['grid', 'wide', 'stacked'])
const knownChartTypes = new Set(SALES_CHART_CATALOG.flatMap(supportedChartTypes))

function supportedChartTypes(chart) {
  return [chart.type, ...(chart.alternateTypes ?? [])]
}

function cleanText(value, maximumLength = 80) {
  return value.trim().replace(/^["“']|["”']$/g, '').trim().slice(0, maximumLength)
}

function normalizeChartName(value) {
  const name = cleanText(value).toLowerCase()
    .replace(/^(?:the )?(?:chart|graph) /, '')
    .replace(/ (?:chart|graph)$/, '')
  return SALES_CHART_CATALOG.find(({ id, title, aliases }) => (
    id === name || title.toLowerCase() === name || aliases.some((alias) => alias.toLowerCase() === name)
  ))
}

function findChartForType(value, type) {
  const name = cleanText(value).toLowerCase()
  return SALES_CHART_CATALOG.find((chart) => (
    chart.type === type
    && [chart.id, chart.title, ...chart.aliases].some((candidate) => candidate.toLowerCase() === name)
  )) ?? SALES_CHART_CATALOG.find((chart) => (
    chart.type === type && (chart.sourceAliases ?? []).some((candidate) => candidate.toLowerCase() === name)
  ))
}

export function normalizeSalesDesign(value = {}) {
  const order = Array.isArray(value.chart_order)
    ? [...new Set(value.chart_order.filter((id) => chartIds.has(id)))].slice(0, SALES_CHART_CATALOG.length)
    : [...DEFAULT_SALES_CHART_ORDER]

  const chartTitles = {}
  if (value.chart_titles && typeof value.chart_titles === 'object' && !Array.isArray(value.chart_titles)) {
    for (const [id, title] of Object.entries(value.chart_titles)) {
      if (chartIds.has(id) && typeof title === 'string' && title.trim()) {
        chartTitles[id] = title.trim().slice(0, 80)
      }
    }
  }

  const chartLabels = {}
  if (value.chart_labels && typeof value.chart_labels === 'object' && !Array.isArray(value.chart_labels)) {
    for (const [id, labels] of Object.entries(value.chart_labels)) {
      const chart = chartById.get(id)
      if (
        chart
        && Array.isArray(labels)
        && labels.length === chart.labelCount
        && labels.every((label) => typeof label === 'string' && label.trim() && label.length <= 40)
      ) {
        chartLabels[id] = labels.map((label) => label.trim())
      }
    }
  }

  const chartTypes = {}
  if (value.chart_types && typeof value.chart_types === 'object' && !Array.isArray(value.chart_types)) {
    for (const [id, type] of Object.entries(value.chart_types)) {
      const chart = chartById.get(id)
      if (chart && supportedChartTypes(chart).includes(type)) chartTypes[id] = type
    }
  }

  return {
    chart_order: order,
    chart_titles: chartTitles,
    chart_labels: chartLabels,
    chart_layout: layouts.has(value.chart_layout) ? value.chart_layout : 'grid',
    ...(Object.keys(chartTypes).length ? { chart_types: chartTypes } : {}),
  }
}

function changeChartType(design, target, type) {
  const names = [target, target.replace(/^(?:the\s+)?(?:chart|graph)\s+/i, '')]
    .map((name) => name.trim().replace(/^["'“‘]|["'”’]$/g, '').trim().toLowerCase())
  const matches = design.chart_order.map((id) => chartById.get(id)).filter((chart) => (
    [chart.id, design.chart_titles[chart.id] ?? chart.title].some((value) => names.includes(value.toLowerCase()))
  ))
  if (matches.length !== 1) {
    const choices = matches.length ? ` (${matches.map(({ id }) => id).join(', ')})` : ''
    return { error: `Could not identify exactly one chart. Use its full displayed title or a unique chart ID${choices}.` }
  }

  const [chart] = matches
  const types = supportedChartTypes(chart)
  const title = design.chart_titles[chart.id] ?? chart.title
  if (!types.includes(type)) {
    return { error: `The ${type} chart type is unsupported for "${title}". Supported types: ${types.join(', ')}.` }
  }
  if ((design.chart_types?.[chart.id] ?? chart.type) === type) {
    return { error: `"${title}" already uses the ${type} chart type.` }
  }

  return {
    design: { chart_types: { ...design.chart_types, [chart.id]: type } },
    answer: `Changed "${title}" to a ${type} chart.`,
  }
}

function activeChart(design, value) {
  const chart = normalizeChartName(value)
    ?? SALES_CHART_CATALOG.find(({ id }) => (
      design.chart_order.includes(id)
      && design.chart_titles[id]?.toLowerCase() === cleanText(value).toLowerCase()
    ))
  return chart && design.chart_order.includes(chart.id) ? chart : null
}

function isDesignIntent(prompt) {
  return /\b(?:add|create|insert|remove|delete|move|place|put|swap|switch|replace|rename|change|set|use)\b.*\b(?:chart|graph|label|layout|histogram|line chart)\b/i.test(prompt)
}

export function parseSalesDesignPrompt(prompt, currentDesign) {
  const command = prompt.trim().replace(/[.!?]+\s*$/, '')
  const design = normalizeSalesDesign(currentDesign)
  const appearanceCommand = /^(?:please\s+)?(?:(?:change|set)\s+(?:the\s+)?(?:chart|graph)\s+colou?r\b|(?:change|set)\s+(?:the\s+)?(?:background|labels?(?:\s+colou?r)?|text\s+colou?r)\s+(?:to|into)\s+)/i
  if (appearanceCommand.test(command)) return null

  const add = /^add\s+(?:a\s+|an\s+|new\s+)?(?:(line|histogram)(?:\s+chart)?\s+(?:for|of|showing)\s+(.+)|(.+?)\s+(line|histogram)\s+chart)$/i.exec(command)
  if (add) {
    const type = (add[1] ?? add[4]).toLowerCase()
    const requestedChart = add[2] ?? add[3]
    const chart = findChartForType(requestedChart, type)
    if (!chart) {
      return { error: `I can't find a ${type} chart for “${cleanText(requestedChart)}”. Try cumulative sales or monthly sales.` }
    }
    if (design.chart_order.includes(chart.id)) {
      return { error: `${design.chart_titles[chart.id] ?? chart.title} is already on this dashboard.` }
    }
    return {
      design: { ...design, chart_order: [...design.chart_order, chart.id] },
      answer: `Added the ${type} chart “${design.chart_titles[chart.id] ?? chart.title}”.`,
    }
  }

  const relabel = /^(?:change|set|update)\s+(?:the\s+)?labels?\s+(?:of|for)\s+(?:the\s+)?(?:chart|graph)\s+(.+?)\s+to\s+(.+)$/i.exec(command)
  if (relabel) {
    const chart = activeChart(design, relabel[1])
    if (!chart) return { error: `I couldn't find that chart on this dashboard.` }
    const labels = relabel[2].split(',').map((label) => cleanText(label, 40))
    if (labels.length !== chart.labelCount || labels.some((label) => !label)) {
      return { error: `Provide ${chart.labelCount} comma-separated labels for ${design.chart_titles[chart.id] ?? chart.title}.` }
    }
    return {
      design: { ...design, chart_labels: { ...design.chart_labels, [chart.id]: labels } },
      answer: `Updated the labels for “${design.chart_titles[chart.id] ?? chart.title}”.`,
    }
  }

  const remove = /^(?:remove|delete)\s+(?:the\s+)?(?:chart|graph)\s+(.+)$/i.exec(command)
  if (remove) {
    const chart = activeChart(design, remove[1])
    if (!chart) return { error: 'Name a chart that is currently on this dashboard.' }
    if (design.chart_order.length === 1) return { error: 'Keep at least one chart on the dashboard.' }
    const chartTitles = { ...design.chart_titles }
    const chartLabels = { ...design.chart_labels }
    delete chartTitles[chart.id]
    delete chartLabels[chart.id]
    return {
      design: {
        ...design,
        chart_order: design.chart_order.filter((id) => id !== chart.id),
        chart_titles: chartTitles,
        chart_labels: chartLabels,
      },
      answer: `Removed “${design.chart_titles[chart.id] ?? chart.title}” from the dashboard.`,
    }
  }

  const move = /^(?:move|place|put)\s+(?:the\s+)?(?:chart|graph)\s+(.+?)\s+(before|after)\s+(?:the\s+)?(?:chart|graph)\s+(.+)$/i.exec(command)
  if (move) {
    const source = activeChart(design, move[1])
    const target = activeChart(design, move[3])
    if (!source || !target) return { error: 'Name two charts that are currently on this dashboard.' }
    if (source.id === target.id) return { error: 'Choose two different charts to change their positions.' }
    const order = design.chart_order.filter((id) => id !== source.id)
    const targetIndex = order.indexOf(target.id) + (move[2].toLowerCase() === 'after' ? 1 : 0)
    order.splice(targetIndex, 0, source.id)
    return { design: { ...design, chart_order: order }, answer: `Moved “${design.chart_titles[source.id] ?? source.title}” ${move[2]} “${design.chart_titles[target.id] ?? target.title}”.` }
  }

  const swap = /^(?:swap|switch|replace)\s+(?:the\s+)?(?:positions? of\s+)?(?:the\s+)?(?:charts?|graphs?)\s+(.+?)\s+(?:with|and)\s+(?:(?:the\s+)?(?:chart|graph)\s+)?(.+)$/i.exec(command)
  if (swap) {
    const first = activeChart(design, swap[1])
    const second = activeChart(design, swap[2])
    if (!first || !second) return { error: 'Name two charts that are currently on this dashboard.' }
    const order = [...design.chart_order]
    const firstIndex = order.indexOf(first.id)
    const secondIndex = order.indexOf(second.id)
    const firstId = order[firstIndex]
    order[firstIndex] = order[secondIndex]
    order[secondIndex] = firstId
    return { design: { ...design, chart_order: order }, answer: `Swapped the positions of “${design.chart_titles[first.id] ?? first.title}” and “${design.chart_titles[second.id] ?? second.title}”.` }
  }

  const layout = /^(?:use|switch to|set)\s+(?:the\s+)?(?:(?:a|the)\s+)?(grid|wide|stacked|two[- ]column|three[- ]column|single[- ]column|2[- ]column|3[- ]column|1[- ]column)\s+layout$/i.exec(command)
  if (layout) {
    const value = layout[1].toLowerCase()
    const chartLayout = value === 'wide' || value === 'three-column' || value === '3-column'
      ? 'wide'
      : value === 'stacked' || value === 'single-column' || value === '1-column'
        ? 'stacked'
        : 'grid'
    return { design: { ...design, chart_layout: chartLayout }, answer: `Changed the dashboard to the ${chartLayout} layout.` }
  }

  const explicitType = /^(?:please\s+)?(?:change|set)\s+(?:the\s+)?chart\s+type\s+(?:of|for)\s+(.+)\s+to\s+(?:(?:a|an)\s+)?(.+?)(?:\s+(?:chart|graph|plot))?$/i.exec(command)
  if (explicitType) return changeChartType(design, explicitType[1], explicitType[2].toLowerCase())
  const rename = /^(?:rename|change|set)\s+(?:the\s+)?(?:chart|graph)\s+(.+?)\s+to\s+(.+)$/i.exec(command)
  const typeEdit = /^(?:please\s+)?(?:change|switch|convert|set)\s+(.+)\s+(?:to|into)\s+(?:(a|an)\s+)?(.+?)\s+(?:chart|graph|plot)$/i.exec(command)
  // A bare, unrecognized destination in the legacy rename form is a title,
  // not a type. An article or explicit type command keeps unsupported types out of renaming.
  if (typeEdit && (!rename || typeEdit[2] || knownChartTypes.has(typeEdit[3].toLowerCase()))) {
    return changeChartType(design, typeEdit[1], typeEdit[3].toLowerCase())
  }

  if (rename) {
    const name = cleanText(rename[1]).toLowerCase()
    const catalogMatch = activeChart(design, rename[1])
    const matches = design.chart_order.filter((id) => (
      id === catalogMatch?.id || design.chart_titles[id]?.toLowerCase() === name
    ))
    if (matches.length !== 1) return { error: 'Could not identify exactly one chart to rename. Use its full displayed title or a unique chart ID.' }
    const [id] = matches
    const destination = typeEdit ? rename[2].replace(/\s+(?:chart|graph|plot)$/i, '') : rename[2]
    const title = cleanText(destination, 80)
    if (!title) return { error: 'Give the chart a title between 1 and 80 characters.' }
    return {
      design: { ...design, chart_titles: { ...design.chart_titles, [id]: title } },
      answer: `Renamed the chart to “${title}”.`,
    }
  }

  if (isDesignIntent(command)) {
    return { error: 'Try changing Sales mix by category to a pie chart, adding a cumulative sales line chart or monthly sales histogram, renaming a chart, changing its labels, moving charts, or choosing a grid, wide, or stacked layout.' }
  }
  return null
}
