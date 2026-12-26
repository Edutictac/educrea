// Cancelling cuts the connection, and right after that the server keeps as a proposal what was already charged. Without
// asking for the proposals again, the teacher would generate (and spend) a second time.
import { listProposals, type Proposal } from './ai'

const WAITS = [300, 700, 1500, 2500]  // ms before each look: the server saves it once it notices the cut
const pause = (ms: number) => new Promise(resolve => setTimeout(resolve, ms))

// The ones there were before generating, to recognise the new one. null when they cannot be read.
export async function knownProposals(projectId: string): Promise<Set<string> | null> {
  try { return new Set((await listProposals(projectId)).map(item => item.id)) } catch { return null }
}

export async function savedAfterCancelling(projectId: string, known: Set<string> | null, waits = WAITS): Promise<Proposal | null> {
  if (!known) return null
  for (const wait of waits) {
    await pause(wait)
    const list = await listProposals(projectId).catch(() => [])
    const saved = list.find(item => !known.has(item.id))
    if (saved) return saved
  }
  return null
}

// A fresh list keeps the contents of the proposals that were already opened.
export function mergeProposals(current: Proposal[], fresh: Proposal[]): Proposal[] {
  return fresh.map(item => {
    const opened = current.find(other => other.id === item.id)
    return opened?.changes.some(change => change.after_content !== undefined) ? { ...item, changes: opened.changes } : item
  })
}
