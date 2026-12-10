import { normalizeSalesDesign } from './dashboardDesign'

export function salesPresentationKey(accountId) {
  return `insightos-sales-dashboard-presentation:${accountId ?? 'preview'}`
}

const colors = ['chart_color', 'background_color', 'label_color', 'muted_label_color']

export function readSalesPresentation(accountId) {
  try {
    const saved = JSON.parse(window.localStorage.getItem(salesPresentationKey(accountId)) ?? '{}')
    return {
      title: typeof saved?.title === 'string' && saved.title.trim() ? saved.title.slice(0, 120) : undefined,
      ...Object.fromEntries(colors.filter((key) => /^#[\da-f]{6}$/i.test(saved?.[key])).map((key) => [key, saved[key]])),
      ...normalizeSalesDesign(saved),
    }
  } catch {
    return normalizeSalesDesign()
  }
}
