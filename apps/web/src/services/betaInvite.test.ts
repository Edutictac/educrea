import { describe, expect, it } from 'vitest'
import { betaInvite } from './betaInvite'

const user = { id: '1', email: 'a@example.org' }
describe('beta request button', () => {
  it('is offered to visitors and to accounts without a request', () => {
    expect(betaInvite(true, null, undefined)).toBe('request')
    expect(betaInvite(true, { ...user, is_guest: true }, undefined)).toBe('request')
    expect(betaInvite(true, user, null)).toBe('request')
  })
  it('says so when the request is waiting', () => { expect(betaInvite(true, user, 'pending')).toBe('pending') })
  it('is hidden with access, and until the account and its request are known', () => {
    expect(betaInvite(true, { ...user, included_ai_authorized: true }, 'pending')).toBe('hidden')
    expect(betaInvite(true, user, 'accepted')).toBe('hidden')
    expect(betaInvite(true, user, undefined)).toBe('hidden')
    expect(betaInvite(false, null, undefined)).toBe('hidden')
  })
})
