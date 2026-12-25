import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { locale } from '../i18n'
import { checked } from './http'
import { listProposals, getProposal } from './ai'

beforeEach(() => { locale.value = 'es' })  // whatever the language of the machine
afterEach(() => { vi.unstubAllGlobals() })

describe('checked', () => {
  it('returns a good response untouched', async () => {
    const response = new Response('{"a":1}')
    expect(await checked(response)).toBe(response)
    expect(await response.json()).toEqual({ a: 1 })
  })
  it('shows the message of the server', async () => {
    await expect(checked(new Response('{"detail":"Proyecto no encontrado"}', { status: 404 }))).rejects.toThrow('Proyecto no encontrado')
  })
  it('shows the status, never a syntax error, when a proxy answers with HTML or the detail is a list', async () => {
    await expect(checked(new Response('<html>Bad gateway</html>', { status: 502 }))).rejects.toThrow('Error 502')
    await expect(checked(new Response('{"detail":[{"msg":"x"}]}', { status: 422 }))).rejects.toThrow('Error 422')
    await expect(checked(new Response('null', { status: 500 }))).rejects.toThrow('Error 500')
  })
})

it('asks for the contents of a proposal by its own address', async () => {
  const fetchMock = vi.fn().mockImplementation(async () => new Response('[]'))
  vi.stubGlobal('fetch', fetchMock)
  await listProposals('p1'); await getProposal('p1', 'x2')
  expect(fetchMock.mock.calls.map(call => call[0])).toEqual(['/api/projects/p1/ai/proposals', '/api/projects/p1/ai/proposals/x2'])
})
