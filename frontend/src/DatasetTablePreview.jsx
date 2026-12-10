import { useEffect, useState } from 'react'
import { getDatasetTablePreview, normalizeDatasetFile } from './api'
import './DatasetTablePreview.css'

const PAGE_SIZE = 25

export default function DatasetTablePreview({ table }) {
  const { datasetId, fileId, tableIndex, name } = table
  const [offset, setOffset] = useState(0)
  const [request, setRequest] = useState(null)
  const [revision, setRevision] = useState(0)
  const [preparing, setPreparing] = useState(false)
  const [prepareError, setPrepareError] = useState('')
  const controllerKey = [datasetId, fileId, tableIndex, offset, revision].join('/')

  useEffect(() => {
    const controller = new AbortController()
    getDatasetTablePreview(datasetId, fileId, tableIndex, offset, controller.signal)
      .then((page) => {
        if (!controller.signal.aborted) setRequest({ key: controllerKey, page })
      })
      .catch((error) => {
        if (!controller.signal.aborted) setRequest({ key: controllerKey, error })
      })
    return () => controller.abort()
  }, [controllerKey, datasetId, fileId, offset, tableIndex])

  async function prepare() {
    setPreparing(true)
    setPrepareError('')
    try {
      const result = await normalizeDatasetFile(datasetId, fileId)
      if (result?.status !== 'Ready') throw new Error('The file could not be prepared for preview.')
      setRevision((current) => current + 1)
    } catch (error) {
      setPrepareError(error.message)
    } finally {
      setPreparing(false)
    }
  }

  if (request?.key !== controllerKey) return <p role="status">Loading table preview…</p>
  if (request.error?.code === 'normalized_source_unavailable') {
    return (
      <div>
        <p>Prepare this file to preview its rows.</p>
        <button type="button" className="button button-secondary" disabled={preparing} onClick={prepare}>
          {preparing ? 'Preparing…' : 'Prepare table preview'}
        </button>
        {prepareError && <p role="alert">{prepareError}</p>}
      </div>
    )
  }
  if (request.error) return <p role="alert">{request.error.message}</p>
  const { columns, rows, total_rows: total, total_columns: totalColumns } = request.page

  return (
    <section className="dataset-table-preview" aria-label="Dataset row preview">
      <div className="dataset-table-scroll" tabIndex={0} aria-label="Scrollable dataset rows">
        <table aria-label={name ? `${name} row preview` : 'Dataset rows'}>
          <thead><tr>{columns.map((column, index) => <th scope="col" key={index}>{column}</th>)}</tr></thead>
          <tbody>
            {rows.map((row, rowIndex) => (
              <tr key={offset + rowIndex}>
                {row.map((value, index) => <td key={index}>{value === null ? '—' : value}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="dataset-table-pagination">
        <span>{rows.length ? `Rows ${offset + 1}–${offset + rows.length} of ${total.toLocaleString()}` : 'No rows to show'}</span>
        {totalColumns > columns.length && <span>Showing the first {columns.length} of {totalColumns} columns</span>}
        <button type="button" className="button button-secondary" onClick={() => setOffset(offset - PAGE_SIZE)} disabled={offset === 0}>Previous rows</button>
        <button type="button" className="button button-secondary" onClick={() => setOffset(offset + PAGE_SIZE)} disabled={offset + rows.length >= total}>Next rows</button>
      </div>
    </section>
  )
}
