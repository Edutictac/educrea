<script setup lang="ts">
import { checked } from '../services/http'
import { computed, onMounted, ref, watch } from 'vue'
import { t } from '../i18n'
import { downloadVersions, VersionsImpossible } from '../services/versions'
import { downloadFile } from '../services/download'
import { estimateWait, timeOperation, type WaitRange } from '../services/waitTime'
import AiProgress from './AiProgress.vue'
import { useFilesStore, type FileSummary } from '../stores/files'

const props = defineProps<{ projectId: string; embedded?: boolean; refreshKey?: number }>()
const files = useFilesStore()
const open = ref(false)
const shown = ref<{ path: string; html: string } | null>(null)
const error = ref('')
const working = ref(false)
const notice = ref('')
defineExpose({ openLatest })
const documents = computed(() => files.items.filter((item: FileSummary) => item.path.toLowerCase().endsWith('.md')))

async function load() { try { await files.load(props.projectId) } catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') } }
watch(() => props.refreshKey, () => { if (open.value) void load() })
async function toggle() {
  if (open.value) { open.value = false; return }
  error.value = ''; await load(); open.value = true
}
async function openLatest() {
  error.value = ''; await load(); open.value = true
  const preferred = documents.value.find(item => item.path === 'situacion.md') ?? documents.value[0]
  if (preferred) await read(preferred)
}
async function read(item: FileSummary) {
  error.value = ''
  try {
    const response = await fetch(`/api/projects/${props.projectId}/files/${item.id}/render`, { credentials: 'same-origin' })
    await checked(response)
    const data = await response.json() as { html: string; language: string }
    shown.value = { path: item.path, html: `<!doctype html><html lang="${data.language}"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:"><style>img{max-width:100%;height:auto}body{font-family:system-ui,sans-serif;line-height:1.6;margin:1rem}h1,h2{color:#126382}table{border-collapse:collapse;width:100%}th,td{border:1px solid #888;padding:.3rem .5rem;vertical-align:top}pre{background:#f3f3f3;padding:.6rem;overflow:auto}blockquote{border-left:4px solid #bbb;margin-left:0;padding-left:1rem;color:#444}</style>${data.html}` }
  } catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
}
const converting = ref<WaitRange | null | undefined>()
// Worksheets are printed by another engine, with its own times.
async function pdf(event: MouseEvent, item: FileSummary) {
  if (event.ctrlKey || event.metaKey || event.shiftKey) return
  event.preventDefault()
  if (working.value) return
  const task = item.path.toLowerCase() === 'ficha.md' ? 'pdf-ficha' : 'pdf', finished = timeOperation(task)
  working.value = true; error.value = ''; notice.value = ''; converting.value = estimateWait(task) ?? undefined
  if (!converting.value) notice.value = t('pdfWorking')
  try { await downloadFile((event.currentTarget as HTMLAnchorElement).href); finished(); notice.value = t('pdfReady') }
  catch (cause) { notice.value = ''; error.value = cause instanceof Error ? cause.message : t('error') }
  finally { working.value = false; converting.value = undefined }
}
async function versions(item: FileSummary) {
  if (working.value) return
  working.value = true; error.value = ''; notice.value = t('versionsWorking')
  try { await downloadVersions(props.projectId, item.id); notice.value = t('versionsReady') }
  catch (cause) {
    notice.value = ''
    error.value = cause instanceof VersionsImpossible ? t('versionsImpossible') : cause instanceof Error ? cause.message : t('error')
  } finally { working.value = false }
}
onMounted(() => { if (props.embedded && !open.value) void toggle() })
</script>

<template>
  <section class="card" :class="{ 'panel-embedded': embedded }">
    <div v-if="!embedded" class="actions"><button type="button" class="secondary" @click="toggle">{{ open ? t('hideMaterials') : t('classMaterials') }}{{ documents.length ? ` (${documents.length})` : '' }}</button></div>
    <div v-if="open">
      <p v-if="!documents.length">{{ t('noMaterials') }}</p>
      <ul v-else class="history-list"><li v-for="item in documents" :key="item.id"><strong>{{ item.path }}</strong>
        <button type="button" class="secondary" @click="read(item)">{{ t('view') }}<span class="sr-only">: {{ item.path }}</span></button>
        <a class="button secondary" :href="`/api/projects/${projectId}/files/${item.id}/export.pdf`" :aria-disabled="working" @click="pdf($event, item)">PDF<span class="sr-only">: {{ item.path }}</span></a>
        <a v-if="item.path.toLowerCase() === 'ficha.md'" class="button secondary" :href="`/api/projects/${projectId}/files/${item.id}/export.pdf?answers=false`" :aria-disabled="working" @click="pdf($event, item)">{{ t('studentPdf') }}<span class="sr-only">: {{ item.path }}</span></a>
        <button v-if="item.path.toLowerCase() === 'ficha.md'" type="button" class="secondary" :title="t('versionsHint')" :aria-disabled="working" @click="versions(item)">{{ t('versionsPdf') }}</button>
        <a class="button secondary" :href="`/api/projects/${projectId}/files/${item.id}/export.docx`">DOCX<span class="sr-only">: {{ item.path }}</span></a>
        <a class="button secondary" :href="`/api/projects/${projectId}/files/${item.id}/export.html`">HTML<span class="sr-only">: {{ item.path }}</span></a></li></ul>
      <AiProgress v-if="converting" simple can-leave :label="t('pdfWorking')" :wait="converting" />
      <p role="status">{{ notice }}</p>
      <p v-if="error" role="alert">{{ error }}</p>
      <template v-if="shown"><h3>{{ shown.path }}</h3>
        <iframe class="reading-frame" sandbox="" :srcdoc="shown.html" :title="shown.path"></iframe></template>
    </div>
  </section>
</template>
