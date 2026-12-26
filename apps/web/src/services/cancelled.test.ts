import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Proposal } from './ai'
import { knownProposals, mergeProposals, savedAfterCancelling } from './cancelled'

const proposal = (id: string, extra: Partial<Proposal> = {}) =>
  ({ id, status: 'pending', summary: id, changes: [{ path: 'situacion.md', base_version: 1 }], ...extra }) as Proposal
function serve(...answers: (Proposal[] | number)[]) {
  const fetch = vi.fn(async () => {
    const answer = answers.length > 1 ? answers.shift()! : answers[0]
    return typeof answer === 'number' ? new Response('{}', { status: answer }) : Response.json(answer)
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}
afterEach(() => { vi.unstubAllGlobals() })

describe('proposals kept after cancelling', () => {
  it('waits for the proposal that the server saves after the cut', async () => {
    const fetch = serve([proposal('old')], [proposal('old')], 503, [proposal('kept'), proposal('old')])
    const known = await knownProposals('p1')
    expect((await savedAfterCancelling('p1', known, [0, 0, 0, 0]))?.id).toBe('kept')
    expect(fetch).toHaveBeenCalledTimes(4)
  })
  it('finds nothing when nothing was charged', async () => {
    const fetch = serve([proposal('old')])
    expect(await savedAfterCancelling('p1', new Set(['old']), [0, 0])).toBeNull()
    expect(fetch).toHaveBeenCalledTimes(2)
  })
  it('does not take an old proposal for the new one when the first list failed', async () => {
    serve(503, [proposal('old')])
    expect(await savedAfterCancelling('p1', await knownProposals('p1'), [0])).toBeNull()
  })
  it('keeps the contents already read and takes the new state', () => {
    const opened = proposal('a', { changes: [{ path: 'situacion.md', base_version: 1, after_content: 'text' }] })
    const merged = mergeProposals([opened, proposal('gone')], [proposal('b'), proposal('a', { status: 'applied' })])
    expect(merged.map(item => [item.id, item.status, item.changes[0].after_content]))
      .toEqual([['b', 'pending', undefined], ['a', 'applied', 'text']])
  })
})
