import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import DatasetManualOptions from './DatasetManualOptions'
import * as api from './api'

vi.mock('./api', () => ({
  cleanedDatasetDownloadUrl: vi.fn(() => '/derived.csv'),
  confirmCleaningPreview: vi.fn(),
  createCleaningPreview: vi.fn(),
  createConversation: vi.fn(),
  getDatasetFile: vi.fn(),
  getDatasetTransformations: vi.fn(),
}))

const file = {
  id: 12,
  normalization_result: { tables: [{ schema: [{ name: 'id' }, { name: 'amount' }] }] },
}
const preview = {
  id: 31,
  status: 'Requested',
  plan_fingerprint: 'a'.repeat(64),
  preview: { rows_before: 3, rows_after: 2, columns_before: 2, columns_after: 2 },
}

afterEach(() => {
  cleanup()
  vi.resetAllMocks()
})

it('previews a column operation and confirms only the exact previewed plan', async () => {
  api.createConversation.mockResolvedValue({ id: 20 })
  api.createCleaningPreview.mockResolvedValue(preview)
  api.confirmCleaningPreview.mockResolvedValue({ ...preview, status: 'Completed', execution_id: 31 })
  const onApplied = vi.fn()
  render(<DatasetManualOptions file={file} projectId="3" datasetId="8" onApplied={onApplied} />)
  fireEvent.click(screen.getByText('Manual transformations and versions'))
  fireEvent.change(screen.getByLabelText('Transformation operation'), { target: { value: 'drop' } })
  fireEvent.change(screen.getByLabelText('Column to transform'), { target: { value: 'amount' } })
  fireEvent.click(screen.getByRole('button', { name: 'Preview changes' }))

  expect(await screen.findByText('Review the proposed change')).toBeTruthy()
  expect(api.createCleaningPreview).toHaveBeenCalledWith('8', 12, {
    conversation_id: 20,
    table_index: 0,
    steps: [{ step_id: 'manual-edit', operation_id: 'da.column_removal', configuration: { columns: ['amount'] } }],
  })
  expect(api.confirmCleaningPreview).not.toHaveBeenCalled()

  fireEvent.change(screen.getByLabelText('Transformation operation'), { target: { value: 'duplicates' } })
  expect(screen.queryByRole('button', { name: 'Confirm and save derived copy' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Preview changes' }))
  fireEvent.click(await screen.findByRole('button', { name: 'Confirm and save derived copy' }))
  expect(await screen.findByText('Derived copy saved')).toBeTruthy()
  expect(api.confirmCleaningPreview).toHaveBeenCalledWith('8', 12, 31, {
    conversation_id: 20, plan_fingerprint: preview.plan_fingerprint,
  })
  expect(onApplied).toHaveBeenCalledOnce()
})

it('shows validation errors and offers no confirmation when preview fails', async () => {
  api.createCleaningPreview.mockRejectedValue(new Error('The conversion would lose precision.'))
  render(<DatasetManualOptions file={file} projectId="3" datasetId="8" conversationId={20} />)
  fireEvent.click(screen.getByText('Manual transformations and versions'))
  fireEvent.click(screen.getByRole('button', { name: 'Preview changes' }))

  expect((await screen.findByRole('alert')).textContent).toContain('lose precision')
  expect(screen.queryByRole('button', { name: 'Confirm and save derived copy' })).toBeNull()
  expect(api.confirmCleaningPreview).not.toHaveBeenCalled()
})
