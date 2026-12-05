export const salesPresentationKey = 'insightos-sales-dashboard-presentation'

const colors = ['chart_color', 'background_color', 'label_color', 'muted_label_color']

export function readSalesPresentation() {
  try {
    const saved = JSON.parse(window.localStorage.getItem(salesPresentationKey) ?? '{}')
    return {
      title: typeof saved?.title === 'string' && saved.title.trim() ? saved.title.slice(0, 120) : undefined,
      ...Object.fromEntries(colors.filter((key) => /^#[\da-f]{6}$/i.test(saved?.[key])).map((key) => [key, saved[key]])),
    }
  } catch {
    return {}
  }
}
