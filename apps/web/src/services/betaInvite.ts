import type { User } from '../stores/auth'

export type BetaInviteState = 'hidden' | 'request' | 'pending'

// `request` is the account's waiting-list status: undefined while it is being read, null when there is no request.
export function betaInvite(ready: boolean, user: User | null, request: string | null | undefined): BetaInviteState {
  if (!ready || user?.included_ai_authorized) return 'hidden'
  if (!user || user.is_guest) return 'request'
  if (request === undefined || request === 'accepted') return 'hidden'
  return request === 'pending' ? 'pending' : 'request'
}
