import { describe, expect, it } from 'vitest'
import { useWorkspaceRefresh } from './workspaceRefresh'

describe('workspace refresh', () => {
  it('rebuilds the workspace when there is nothing to lose', () => {
    const { contentKey, workspaceKey, pending, refresh } = useWorkspaceRefresh(() => false)
    refresh()
    expect([contentKey.value, workspaceKey.value, pending.value]).toEqual([1, 1, false])
  })
  it('keeps unsaved edits and offers to reload instead', () => {
    let dirty = true
    const { contentKey, workspaceKey, pending, refresh, reload } = useWorkspaceRefresh(() => dirty)
    refresh()
    expect([contentKey.value, workspaceKey.value, pending.value]).toEqual([1, 0, true])
    reload()
    expect([workspaceKey.value, pending.value]).toEqual([1, false])
    dirty = false
    refresh()
    expect([contentKey.value, workspaceKey.value, pending.value]).toEqual([2, 2, false])
  })
})
