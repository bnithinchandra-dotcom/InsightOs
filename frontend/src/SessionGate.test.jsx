import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import SessionGate from './SessionGate'
import { getProjects, setApiAccount } from './api'
import { readSalesPresentation, salesPresentationKey } from './salesDashboardPresentation'

function json(body, status = 200) {
  return new Response(JSON.stringify(body), { status })
}

function Workspace({ onSignOut }) {
  const [selection, setSelection] = useState('')
  return (
    <section>
      <label>Selected data<input value={selection} onChange={(event) => setSelection(event.target.value)} /></label>
      <button type="button" onClick={onSignOut}>Sign out</button>
    </section>
  )
}

afterEach(() => {
  cleanup()
  setApiAccount(null)
  vi.unstubAllGlobals()
  localStorage.removeItem(salesPresentationKey(1))
})

it('keeps a saved dashboard presentation scoped to its account', () => {
  localStorage.setItem(salesPresentationKey(1), JSON.stringify({ title: 'Alice layout' }))
  expect(readSalesPresentation(1).title).toBe('Alice layout')
  expect(readSalesPresentation(2).title).toBeUndefined()
})

it('requires sign-in, sends cookie-session headers and clears the workspace on expiry', async () => {
  const fetch = vi.fn(async (input) => {
    const path = new URL(String(input), window.location.origin).pathname
    if (path === '/api/v1/auth/login') return json({ id: 42 })
    return json({ detail: 'Sign in to continue.' }, 401)
  })
  vi.stubGlobal('fetch', fetch)
  render(<SessionGate><Workspace /></SessionGate>)

  await screen.findByRole('heading', { name: 'Sign in to InsightOS' })
  expect(screen.queryByLabelText('Selected data')).toBeNull()
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'alice@example.invalid' } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'fixture password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  fireEvent.change(await screen.findByLabelText('Selected data'), { target: { value: 'Alice only' } })
  expect(fetch.mock.calls[1][1]).toMatchObject({
    credentials: 'include', headers: { 'X-InsightOS-Request': '1' },
  })

  await expect(getProjects()).rejects.toMatchObject({ status: 401 })
  await screen.findByRole('heading', { name: 'Sign in to InsightOS' })
  expect(screen.queryByDisplayValue('Alice only')).toBeNull()
  expect(fetch.mock.calls[2][1].headers['X-InsightOS-Account']).toBe('42')
})

it('remounts the workspace when a different account signs in after logout', async () => {
  const fetch = vi.fn(async (input) => {
    const path = new URL(String(input), window.location.origin).pathname
    switch (path) {
      case '/api/v1/workspace/profile': return json({ profile: { id: 1 } })
      case '/api/v1/auth/logout': return json({ signed_out: true })
      case '/api/v1/auth/login': return json({ id: 2 })
      default: return json({}, 404)
    }
  })
  vi.stubGlobal('fetch', fetch)
  render(<SessionGate><Workspace /></SessionGate>)
  fireEvent.change(await screen.findByLabelText('Selected data'), { target: { value: 'Alice only' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  await screen.findByRole('heading', { name: 'Sign in to InsightOS' })
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'bob@example.invalid' } })
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'fixture password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }))
  expect((await screen.findByLabelText('Selected data')).value).toBe('')
})

it('switches to sign-up and lets the user reveal their password', async () => {
  const fetch = vi.fn(async (input) => {
    const path = new URL(String(input), window.location.origin).pathname
    if (path === '/api/v1/auth/register') return json({ id: 43 }, 201)
    return json({ detail: 'Sign in to continue.' }, 401)
  })
  vi.stubGlobal('fetch', fetch)
  render(<SessionGate><Workspace /></SessionGate>)

  fireEvent.click(await screen.findByRole('button', { name: 'Create an account' }))
  expect(screen.getByRole('heading', { name: 'Create an InsightOS account' })).toBeTruthy()
  const password = screen.getByLabelText('Password')
  expect(password.minLength).toBe(12)
  fireEvent.click(screen.getByRole('button', { name: 'Show password' }))
  expect(password.type).toBe('text')
  fireEvent.click(screen.getByRole('button', { name: 'Hide password' }))
  expect(password.type).toBe('password')
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Alex' } })
  fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'alex@example.invalid' } })
  fireEvent.change(password, { target: { value: 'fixture password' } })
  fireEvent.click(screen.getByRole('button', { name: 'Create account' }))
  expect(await screen.findByLabelText('Selected data')).toBeTruthy()
  expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({
    display_name: 'Alex', email: 'alex@example.invalid', password: 'fixture password',
  })
})
