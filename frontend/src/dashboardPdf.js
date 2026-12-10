import { toCanvas } from 'html-to-image'
import { jsPDF } from 'jspdf'

const svgPresentation = [
  'fill', 'fill-opacity', 'stroke', 'stroke-width', 'stroke-opacity', 'stroke-dasharray',
  'stroke-linecap', 'stroke-linejoin', 'opacity', 'font-family', 'font-size',
  'font-weight', 'font-style', 'text-anchor', 'dominant-baseline',
]

function filename(title) {
  const name = title.replace(/[<>:"/\\|?*\u0000-\u001f]/g, '-').trim().replace(/[. ]+$/, '').slice(0, 120)
  return `${name || 'Dashboard'}.pdf`
}

export async function exportDashboardPdf(dashboard, title) {
  await document.fonts.ready
  const copy = dashboard.cloneNode(true)
  copy.classList.add('dashboard-pdf-copy')
  copy.setAttribute('inert', '')
  copy.setAttribute('aria-hidden', 'true')
  if (copy.querySelector('h2')?.textContent !== title) {
    const heading = document.createElement('h2')
    heading.textContent = title
    copy.prepend(heading)
  }
  document.body.append(copy)

  try {
    // html-to-image copies an SVG subtree without the stylesheet rules for its children.
    for (const element of copy.querySelectorAll('svg *')) {
      const computed = getComputedStyle(element)
      for (const property of svgPresentation) {
        element.style.setProperty(property, computed.getPropertyValue(property))
      }
    }
    const bounds = copy.getBoundingClientRect()
    const blocks = [...copy.querySelectorAll(
      '.dashboard-chart-card, .sales-chart, .sales-kpis, .canvas-metrics, .dashboard-findings > li',
    )].map((element) => element.getBoundingClientRect())
    const computed = getComputedStyle(copy)
    const image = await toCanvas(copy, {
      pixelRatio: 2,
      backgroundColor: computed.backgroundColor,
      style: { position: 'static', margin: '0' },
    })
    const pdf = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' })
    pdf.setProperties({ title })
    const margin = 10
    const pageWidth = pdf.internal.pageSize.getWidth() - 2 * margin
    const pageHeight = pdf.internal.pageSize.getHeight() - 2 * margin
    const scale = pageWidth / image.width
    const pagePixels = Math.floor(pageHeight / scale)
    const imageRatio = image.height / bounds.height
    const ranges = blocks.map(({ top, bottom }) => [
      Math.floor((top - bounds.top) * imageRatio),
      Math.ceil((bottom - bounds.top) * imageRatio),
    ])
    const page = document.createElement('canvas')
    page.width = image.width
    const context = page.getContext('2d')

    for (let start = 0; start < image.height;) {
      let end = Math.min(start + pagePixels, image.height)
      // Move the page break above any chart it would cut through, space permitting.
      while (end < image.height) {
        const crossing = ranges.find(([top, bottom]) => top < end && end < bottom)
        if (!crossing || crossing[0] <= start + pagePixels / 3) break
        end = crossing[0]
      }
      const height = end - start
      page.height = height
      context.drawImage(image, 0, start, image.width, height, 0, 0, page.width, height)
      if (start > 0) pdf.addPage()
      pdf.addImage(page, 'PNG', margin, margin, pageWidth, height * scale, undefined, 'FAST')
      start = end
    }
    pdf.save(filename(title))
  } finally {
    copy.remove()
  }
}
