<script setup lang="ts">
import { checked } from '../services/http'
import { onMounted, ref } from 'vue'
import { intlLocale, t } from '../i18n'
import { useAuthStore } from '../stores/auth'

interface PathInfo { path: string; versions: number; deleted: boolean }
interface Version { id: string; path: string; version: number; source: string; created_at: string; size: number }

const props = defineProps<{ projectId: string; embedded?: boolean }>()
const emit = defineEmits<{ restored: [] }>()
const auth = useAuthStore()
const open = ref(false)
const paths = ref<PathInfo[]>([])
const selected = ref('')
const versions = ref<Version[]>([])
const shown = ref<{ version: number; content: string } | null>(null)
const error = ref('')
const status = ref('')

async function api(path: string, method = 'GET') {
  const response = await fetch(`/api/projects/${props.projectId}/history${path}`, {
    method, credentials: 'same-origin', headers: method === 'GET' ? {} : { 'X-CSRF-Token': auth.csrf } })
  return (await checked(response)).json()
}
function fail(cause: unknown) { error.value = cause instanceof Error ? cause.message : t('error') }
async function toggle() {
  if (open.value) { open.value = false; return }
  error.value = ''; status.value = ''
  try { paths.value = await api('/paths'); open.value = true
    if (!selected.value && paths.value.length) await choose(paths.value[0].path)
  } catch (cause) { fail(cause) }
}
async function choose(path: string) {
  selected.value = path; shown.value = null; error.value = ''
  try { versions.value = await api(`?path=${encodeURIComponent(path)}`) } catch (cause) { fail(cause) }
}
async function view(version: Version) {
  try { shown.value = { version: version.version, content: (await api(`/${version.id}`)).content } } catch (cause) { fail(cause) }
}
async function restore(version: Version) {
  if (!confirm(t('confirmRestoreVersion'))) return
  error.value = ''; status.value = ''
  try {
    await api(`/${version.id}/restore`, 'POST')
    status.value = t('versionRestored')
    paths.value = await api('/paths')
    await choose(version.path)
    emit('restored')
  } catch (cause) { fail(cause) }
}
const sourceLabel = (source: string) => source === 'ai' ? t('sourceAi') : source === 'restore' ? t('sourceRestore') : t('sourceManual')
onMounted(() => { if (props.embedded && !open.value) void toggle() })
</script>

<template>
  <section class="card" :class="{ 'panel-embedded': embedded }">
    <div v-if="!embedded" class="actions"><button type="button" class="secondary" @click="toggle">{{ open ? t('hideHistory') : t('history') }}</button></div>
    <p v-if="error" role="alert">{{ error }}</p><p role="status">{{ status }}</p>
    <div v-if="open">
      <p v-if="!paths.length">{{ t('noHistory') }}</p>
      <template v-else>
        <label>{{ t('historyFile') }}<select :value="selected" @change="choose(($event.target as HTMLSelectElement).value)">
          <option v-for="item in paths" :key="item.path" :value="item.path">{{ item.path }}{{ item.deleted ? ` (${t('deletedFile')})` : '' }}</option></select></label>
        <ul class="history-list"><li v-for="version in versions" :key="version.id">
          <strong>v{{ version.version }}</strong> · {{ new Date(version.created_at).toLocaleString(intlLocale()) }} · {{ sourceLabel(version.source) }} · {{ version.size }} B
          <button type="button" class="secondary" @click="view(version)">{{ t('viewVersion') }}<span class="sr-only">: v{{ version.version }}</span></button>
          <button type="button" @click="restore(version)">{{ t('restoreVersion') }}<span class="sr-only">: v{{ version.version }}</span></button></li></ul>
        <template v-if="shown"><h4>v{{ shown.version }}</h4><pre class="history-view" tabindex="0" role="group" :aria-label="`${selected} v${shown.version}`">{{ shown.content }}</pre></template>
      </template>
    </div>
  </section>
</template>
