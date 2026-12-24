import { useRef, useState } from 'react'
import {
  cleanedDatasetDownloadUrl,
  confirmCleaningPreview,
  createCleaningPreview,
  createConversation,
  getDatasetFile,
  getDatasetTransformations,
} from './api'
import { fileTables } from './datasetTables'
import DatasetTablePreview from './DatasetTablePreview'

const operations = {
  duplicates: { label: 'Remove exact duplicate rows', id: 'da.remove_duplicate_rows' },
  drop: { label: 'Drop a column', id: 'da.column_removal' },
  type: { label: 'Convert a column type', id: 'da.type_conversion' },
  missing: { label: 'Drop rows with missing values', id: 'da.missing_value_handling' },
}

export default function DatasetManualOptions({ file, projectId, datasetId, conversationId, onApplied }) {
  const tables = fileTables(file)
  const [tableIndex, setTableIndex] = useState('0')
  const [operation, setOperation] = useState('duplicates')
  const [column, setColumn] = useState('')
  const [targetType, setTargetType] = useState('integer')
  const [emptyAsMissing, setEmptyAsMissing] = useState(false)
  const [plan, setPlan] = useState(null)
  const [versions, setVersions] = useState([])
  const [historyLoaded, setHistoryLoaded] = useState(false)
  const [inspectedTable, setInspectedTable] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const planConversation = useRef(conversationId)
  const activeRequest = useRef(false)
  const table = tables.find((item) => String(item.index) === tableIndex)
  if (!table?.columns.length) return null

  function change(setter, value) {
    setter(value)
    setPlan(null)
    setInspectedTable(null)
    setError('')
  }

  async function run(action, callback) {
    if (activeRequest.current) return
    activeRequest.current = true
    setBusy(action)
    setError('')
    try {
      await callback()
    } catch (requestError) {
      setError(requestError.message)
    } finally {
      setBusy('')
      activeRequest.current = false
    }
  }

  function preview(event) {
    event.preventDefault()
    setPlan(null)
    setInspectedTable(null)
    const configuration = { columns: operation === 'duplicates' ? table.columns : [column] }
    if (operation === 'duplicates') configuration.keep = 'first'
    if (operation === 'type') configuration.target_type = targetType
    if (operation === 'missing') {
      configuration.strategy = 'drop_rows'
      configuration.empty_strings_as_missing = emptyAsMissing
    }
    run('preview', async () => {
      planConversation.current ??= (await createConversation({
        project_id: Number(projectId), dataset_id: Number(datasetId),
      })).id
      setPlan(await createCleaningPreview(datasetId, file.id, {
        conversation_id: Number(planConversation.current),
        table_index: table.index,
        steps: [{ step_id: 'manual-edit', operation_id: operations[operation].id, configuration }],
      }))
    })
  }

  function confirm() {
    run('confirm', async () => {
      const result = await confirmCleaningPreview(datasetId, file.id, plan.id, {
        conversation_id: Number(planConversation.current),
        plan_fingerprint: plan.plan_fingerprint,
      })
      setPlan(result)
      if (result.status === 'Completed') await onApplied()
    })
  }

  function loadVersions() {
    run('history', async () => {
      setVersions(await getDatasetTransformations(datasetId, file.id))
      setHistoryLoaded(true)
    })
  }

  function inspect(fileId, index) {
    run('inspect', async () => {
      const selectedFile = fileId === file.id ? file : await getDatasetFile(datasetId, fileId)
      const selectedTable = fileTables(selectedFile).find((item) => item.index === index)
      if (!selectedTable) throw new Error('This version does not have a ready table preview.')
      setInspectedTable({
        ...selectedTable, datasetId, fileId, tableIndex: index,
        name: `${selectedFile.filename} · ${selectedTable.name}`,
      })
    })
  }

  return (
    <details className="dataset-manual-options">
      <summary>Manual transformations and versions</summary>
      <p className="muted">Preview a change, then confirm to save a derived copy. This file stays available as the original.</p>
      <form onSubmit={preview}>
        {tables.length > 1 && <label>Table
          <select value={tableIndex} onChange={(event) => {
            setColumn('')
            change(setTableIndex, event.target.value)
          }} disabled={Boolean(busy)}>
            {tables.map((item) => <option key={item.id} value={item.index}>{item.name}</option>)}
          </select>
        </label>}
        <label>Transformation
          <select aria-label="Transformation operation" value={operation}
            onChange={(event) => change(setOperation, event.target.value)} disabled={Boolean(busy)}>
            {Object.entries(operations).map(([key, item]) => <option key={key} value={key}>{item.label}</option>)}
          </select>
        </label>
        {operation !== 'duplicates' && <label>Column to transform
          <select required value={column} onChange={(event) => change(setColumn, event.target.value)} disabled={Boolean(busy)}>
            <option value="">Choose a column</option>
            {table.columns.map((name, index) => <option key={index} value={name}>{name}</option>)}
          </select>
        </label>}
        {operation === 'type' && <label>New type
          <select value={targetType} onChange={(event) => change(setTargetType, event.target.value)} disabled={Boolean(busy)}>
            <option value="integer">Integer</option>
            <option value="floating">Decimal number</option>
            <option value="string">Text</option>
            <option value="boolean">Boolean</option>
          </select>
        </label>}
        {operation === 'type' && <p className="muted">Converting text to a number can change its formatting, including leading zeros in identifiers.</p>}
        {operation === 'missing' && <label>
          <input type="checkbox" checked={emptyAsMissing}
            onChange={(event) => change(setEmptyAsMissing, event.target.checked)} disabled={Boolean(busy)} />
          Treat empty strings as missing
        </label>}
        <button className="button button-secondary" type="submit" disabled={Boolean(busy)}>
          {busy === 'preview' ? 'Preparing preview…' : 'Preview changes'}
        </button>
      </form>
      {error && <p role="alert" className="data-error-note">{error}</p>}
      {plan && <section className="dataset-manual-preview" aria-label="Transformation preview">
        <h4>{plan.status === 'Completed' ? 'Derived copy saved' : 'Review the proposed change'}</h4>
        <p>{plan.preview?.rows_before} → {plan.preview?.rows_after} rows · {plan.preview?.columns_before} → {plan.preview?.columns_after} columns</p>
        {plan.preview?.expected_behavior?.map((item) => (
          <p key={item.step_id}>{operations[operation].label}{item.columns?.length > 0 && ` · ${item.columns.join(', ')}`}</p>
        ))}
        {plan.status === 'Requested' && <button className="button button-primary" type="button"
          disabled={Boolean(busy)} onClick={confirm}>
          {busy === 'confirm' ? 'Saving derived copy…' : 'Confirm and save derived copy'}
        </button>}
        {plan.status === 'Completed' && <>
          <a href={cleanedDatasetDownloadUrl({
            dataset_id: datasetId, file_id: file.id, execution_id: plan.execution_id,
          }, 'csv')}>Download derived CSV</a>
          {plan.cleaned_file_id && <div className="data-analysis-controls">
            <button type="button" className="text-link" disabled={Boolean(busy)}
              onClick={() => inspect(plan.cleaned_file_id, 0)}>Preview derived copy</button>
            <button type="button" className="text-link" disabled={Boolean(busy)}
              onClick={() => inspect(file.id, plan.table_index)}>Preview original</button>
          </div>}
        </>}
        {inspectedTable && <DatasetTablePreview key={inspectedTable.id} table={inspectedTable} />}
        <details>
          <summary>Source and validation details</summary>
          <p>Plan fingerprint <code>{plan.plan_fingerprint}</code></p>
          <p>Normalized source <code>{plan.normalized_table_sha256}</code></p>
          <ul>{plan.preview?.validation?.map((item) => <li key={item}>{item}</li>)}</ul>
        </details>
      </section>}
      <p><button type="button" className="text-link" disabled={Boolean(busy)} onClick={loadVersions}>
        Load saved versions
      </button></p>
      {historyLoaded && (versions.length > 0 ? (
        <ul aria-label="Saved derived versions">{versions.filter((version) => version.artifact).map((version) => (
          <li key={version.id}>
            Version {version.id} · {version.artifact.rows} rows · {version.artifact.columns} columns{' '}
            <a href={cleanedDatasetDownloadUrl({ dataset_id: datasetId, file_id: file.id, execution_id: version.id }, 'csv')}>
              Download derived CSV
            </a>
          </li>
        ))}</ul>
      ) : <p>No derived versions have been saved for this file.</p>)}
    </details>
  )
}
