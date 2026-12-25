import { ref } from 'vue'

// Two different refreshes after the AI, a restored version or a conversion writes files: the panels that only read the
// project always update; the workspace is rebuilt too, unless that would throw away what the teacher is writing.
export function useWorkspaceRefresh(hasUnsavedChanges: () => boolean) {
  const contentKey = ref(0)
  const workspaceKey = ref(0)
  const pending = ref(false)

  function reload() { pending.value = false; workspaceKey.value += 1 }
  function refresh() {
    contentKey.value += 1
    if (hasUnsavedChanges()) pending.value = true
    else reload()
  }
  return { contentKey, workspaceKey, pending, refresh, reload }
}
