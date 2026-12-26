<script setup lang="ts">
import { checked } from '../services/http'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import TeacherWorkspace from '../components/TeacherWorkspace.vue'
import AdvancedWorkspace from '../components/AdvancedWorkspace.vue'
import AiAssistant from '../components/AiAssistant.vue'
import ConvertToFicha from '../components/ConvertToFicha.vue'
import MaterialsPanel from '../components/MaterialsPanel.vue'
import PaperGames from '../components/PaperGames.vue'
import DuaPanel from '../components/DuaPanel.vue'
import CapabilitiesPanel from '../components/CapabilitiesPanel.vue'
import SourcesPanel from '../components/SourcesPanel.vue'
import HistoryPanel from '../components/HistoryPanel.vue'
import AssetsPanel from '../components/AssetsPanel.vue'
import AudioPanel from '../components/AudioPanel.vue'
import ProjectViewer from '../components/ProjectViewer.vue'
import { CONVERTIBLE_TO_FICHA, templateStatus } from '../services/templates'
import { useWorkspaceRefresh } from '../services/workspaceRefresh'
import { PROMPT_APP_URL } from '../services/promptBridge'
import { projectTitle } from '../services/pageTitle'
import { keepFocus } from '../services/keepFocus'
import { tabFromKey } from '../services/tabKeys'
import AppIcon from '../components/AppIcon.vue'
import AiPicker from '../components/AiPicker.vue'
import { t } from '../i18n'
import { useProjectsStore } from '../stores/projects'
import { useFilesStore } from '../stores/files'

// Layout: on desktop (≥1100 px) the work tabs are on the left and the viewer stays fixed on the right.
// On smaller screens the viewer becomes the «Vista previa» tab. Tabs use v-show so unsaved edits survive switching.
type Workspace = { hasUnsavedChanges: () => boolean; renamed?: () => Promise<void>; proposalDecided?: (id: string) => void }
type Tab = 'work' | 'assistant' | 'export' | 'tools' | 'preview'
type Tool = 'sources' | 'images' | 'audio' | 'dua' | 'history' | 'capabilities' | 'prompt' | 'settings'
const route = useRoute()
const router = useRouter()
const projects = useProjectsStore()
const id = String(route.params.id)
const title = ref('')
const description = ref('')
const error = ref('')
const status = ref('')
const loaded = ref(false)
const savedDetails = ref(JSON.stringify(['', '']))
const detailsDirty = computed(() => JSON.stringify([title.value, description.value]) !== savedDetails.value)
const mode = ref<'teacher' | 'advanced'>('teacher')
const workspace = ref<Workspace | null>(null)
// Unsaved edits are kept when the AI finishes: `pending` shows a notice that offers to load the new files.
const { contentKey, workspaceKey, pending: reloadPending, refresh, reload } =
  useWorkspaceRefresh(() => workspace.value?.hasUnsavedChanges() ?? false)
// «The first version is ready» lives here because the workspace is rebuilt right after generating it.
const firstVersionReady = ref(false)
const outcome = ref('')  // read aloud from here for the same reason, and because on a phone the notice stays in a hidden tab
const verifiedQuotes = ref(0)
const sourcesVersion = ref(0)
const proposalsVersion = ref(0)
// «Inspírate» → what the teacher wants to change, already written in the assistant. Used once: not again on reload.
const adapt = typeof window !== 'undefined' && typeof window.history.state?.adapt === 'string' ? window.history.state.adapt as string : ''
if (adapt) window.history.replaceState({ ...window.history.state, adapt: undefined }, '')
const tab = ref<Tab>(adapt ? 'assistant' : 'work')
const tool = ref<Tool>('sources')
const filesStore = useFilesStore()
const convertible = ref(false)
const pairs = ref<'tarjetas' | 'emparejar' | null>(null)  // activities that can also be cut out and played on paper
const hasFicha = computed(() => filesStore.items.some(item => item.path === 'ficha.md'))
watch(() => filesStore.items, async () => {
  if (!filesStore.items.some(item => item.path === 'datos.js')) { convertible.value = false; pairs.value = null; return }
  try {
    const template = (await templateStatus(id)).template
    convertible.value = template !== null && CONVERTIBLE_TO_FICHA.includes(template)
    pairs.value = template === 'tarjetas' || template === 'emparejar' ? template : null
  } catch { convertible.value = false; pairs.value = null }
}, { immediate: true })
const hasActivity = computed(() => filesStore.items.some(item => item.path === 'index.html'))
const viewer = ref<{ show: (path?: string) => Promise<void> } | null>(null)
const media = typeof window === 'undefined' ? null : window.matchMedia('(min-width: 1100px)')
const wide = ref(media?.matches ?? true)
const onMedia = (event: MediaQueryListEvent) => { wide.value = event.matches }

const tabs = computed(() => [
  { id: 'work' as const, icon: mode.value === 'teacher' ? 'pencil' : 'code', label: mode.value === 'teacher' ? t('tabBrief') : t('tabEditor'), short: mode.value === 'teacher' ? t('tabShortWork') : t('tabShortEditor') },
  { id: 'assistant' as const, icon: 'sparkles', label: t('tabAssistant'), short: t('tabShortAi') },
  ...(wide.value ? [] : [{ id: 'preview' as const, icon: 'eye', label: t('viewer'), short: t('tabShortView') }]),
  { id: 'export' as const, icon: 'download', label: t('tabExport'), short: t('tabShortExport') },
  { id: 'tools' as const, icon: 'settings', label: t('moreTools'), short: t('tabShortMore') },
])
const tools = computed(() => [
  { id: 'sources' as const, icon: 'library', label: t('sources') },
  { id: 'images' as const, icon: 'image', label: t('projectImages') },
  { id: 'audio' as const, icon: 'music', label: t('projectAudio') },
  { id: 'dua' as const, icon: 'layers', label: t('duaTitle') },
  { id: 'history' as const, icon: 'history', label: t('history') },
  ...(mode.value === 'advanced' ? [{ id: 'capabilities' as const, icon: 'panel-right', label: t('capabilities') }] : []),
  { id: 'prompt' as const, icon: 'sparkles', label: t('promptBridgeTitle') },
  { id: 'settings' as const, icon: 'settings', label: t('projectSettings') },
])
// Opening the assistant looks again: something cancelled may have been saved late.
watch(tab, value => { if (value === 'assistant') proposalsVersion.value += 1 })
watch(wide, value => { if (value && tab.value === 'preview') tab.value = 'work' })
watch(mode, () => { if (tool.value === 'capabilities') tool.value = 'sources' })

async function loadDetails() {
  const response = await fetch(`/api/projects/${id}`)
  await checked(response)
  const project = await response.json() as { title: string; description: string }
  title.value = project.title; description.value = project.description
  savedDetails.value = JSON.stringify([title.value, description.value]); projectTitle.value = title.value
}
// Saving the brief, the AI or a restored version may have changed the name.
function refreshDetails() { if (!detailsDirty.value) void loadDetails().catch(() => undefined) }
function hasUnsavedChanges() { return detailsDirty.value || (workspace.value?.hasUnsavedChanges() ?? false) }
function beforeUnload(event: BeforeUnloadEvent) { if (hasUnsavedChanges()) event.preventDefault() }
onMounted(async () => {
  window.addEventListener('beforeunload', beforeUnload)
  media?.addEventListener('change', onMedia)
  try { await loadDetails(); loaded.value = true }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
})
onBeforeUnmount(() => { projectTitle.value = ''; window.removeEventListener('beforeunload', beforeUnload); media?.removeEventListener('change', onMedia) })
onBeforeRouteLeave(() => !hasUnsavedChanges() || confirm(t('discardChanges')))

function switchMode(next: 'teacher' | 'advanced') {
  if (next === mode.value) return
  if (hasUnsavedChanges() && !confirm(t('discardChanges'))) return
  mode.value = next
  reloadPending.value = false; firstVersionReady.value = false
  error.value = ''; status.value = ''
}
function canGenerate() { return !hasUnsavedChanges() }
function refreshWorkspace() { refresh(); refreshDetails() }
function reloadWorkspace() {
  if (workspace.value?.hasUnsavedChanges() && !confirm(t('discardChanges'))) return
  reload()
}
// After the AI writes something, show it: on small screens jump to the preview tab.
function generated() { refreshWorkspace(); void showPreview() }
async function openDocument() { await viewer.value?.show(); await showPreview() }
async function showPreview() {
  if (wide.value) return
  const restoreFocus = keepFocus()
  tab.value = 'preview'
  await nextTick()
  // The button that was pressed is in the section that has just been hidden.
  if (document.activeElement?.closest('#pane-work, #pane-assistant, #pane-tools')) (document.activeElement as HTMLElement).blur()
  await restoreFocus('#tab-preview')
}
function selectTab(next: Tab) { tab.value = next; if (!wide.value) window.scrollTo({ top: 0 }) }
function onTabKey(event: KeyboardEvent, index: number) {
  const target = tabFromKey(event, index, tabs.value.length)
  if (target === null) return
  const next = tabs.value[target]
  tab.value = next.id
  document.getElementById(`tab-${next.id}`)?.focus()
}
async function saveProject() {
  error.value = ''; status.value = ''
  const before = (JSON.parse(savedDetails.value) as string[])[0]
  try { const updated = await projects.update(id, { title: title.value, description: description.value })
    title.value = updated.title; description.value = updated.description
    savedDetails.value = JSON.stringify([title.value, description.value]); status.value = t('saved')
    projectTitle.value = title.value
    if (updated.title !== before) {
      if (workspace.value?.renamed) await workspace.value.renamed()
      else if (!workspace.value?.hasUnsavedChanges()) refreshWorkspace()
    } }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
}
async function duplicate() {
  try { const copy = await projects.duplicate(id); router.push(`/projects/${copy.id}`) }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
}
async function remove() {
  if (!confirm(t('confirmDeleteProject'))) return
  try { await projects.remove(id); router.push('/projects') }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
}
</script>

<template>
  <section class="project-page" :class="{ 'has-bottom-bar': !wide }">
    <p v-if="error" role="alert">{{ error }}</p>
    <p class="sr-only" role="status">{{ outcome }}</p>
    <template v-if="loaded">
      <div class="project-bar">
        <RouterLink to="/projects" class="button ghost icon-only" :title="t('back')"><AppIcon name="arrow-left" /><span class="sr-only">{{ t('back') }}</span></RouterLink>
        <h1 :title="title">{{ title }}</h1>
        <AiPicker />
        <div class="segmented" role="group" :aria-label="t('mode')">
          <button type="button" :aria-pressed="mode === 'teacher'" @click="switchMode('teacher')">{{ t('teacherMode') }}</button>
          <button type="button" :aria-pressed="mode === 'advanced'" @click="switchMode('advanced')">{{ t('advancedMode') }}</button>
        </div>
      </div>
      <p class="hint mode-hint">{{ mode === 'teacher' ? t('teacherModeHint') : t('advancedModeHint') }}</p>

      <div class="project-layout">
        <div class="work-column">
          <div class="tabbar" :class="{ bottom: !wide }" role="tablist" :aria-label="t('projectSections')">
            <button v-for="(item, index) in tabs" :id="`tab-${item.id}`" :key="item.id" type="button" role="tab"
              :aria-selected="tab === item.id" :aria-controls="`pane-${item.id}`" :tabindex="tab === item.id ? 0 : -1"
              @click="selectTab(item.id)" @keydown="onTabKey($event, index)"><AppIcon :name="item.icon" :size="wide ? 18 : 22" /><span>{{ wide ? item.label : item.short }}</span></button>
          </div>

          <div v-show="tab === 'work'" id="pane-work" role="tabpanel" aria-labelledby="tab-work">
            <div role="status"><p v-if="reloadPending" class="notice">{{ t('projectUpdatedKeepingEdits') }}
              <button type="button" class="secondary" @click="reloadWorkspace">{{ t('loadNewVersion') }}</button></p></div>
            <TeacherWorkspace v-if="mode === 'teacher'" :key="workspaceKey" ref="workspace" v-model:ready="firstVersionReady" v-model:verified="verifiedQuotes" v-model:outcome="outcome" :project-id="id" @generated="generated" @saved="refreshDetails" @resource-changed="viewer?.show()" @open-materials="openDocument" @proposals-changed="proposalsVersion += 1" />
            <AdvancedWorkspace v-else :key="workspaceKey" ref="workspace" :project-id="id" />
          </div>
          <div v-show="tab === 'assistant'" id="pane-assistant" role="tabpanel" aria-labelledby="tab-assistant">
            <AiAssistant :project-id="id" :initial-instruction="adapt" :automatic="mode === 'teacher'" :sources-version="sourcesVersion" :proposals-version="proposalsVersion" :can-generate="canGenerate" @decided="workspace?.proposalDecided?.($event)" @project-changed="firstVersionReady = false; generated()" />
          </div>
          <div v-show="tab === 'export'" id="pane-export" role="tabpanel" aria-labelledby="tab-export" class="card">
            <h2>{{ t('tabExport') }}</h2>
            <p class="hint">{{ t('exportIntro') }}</p>
            <div class="actions"><a class="button" :href="`/api/projects/${id}/export.zip`"><AppIcon name="download" :size="18" />{{ t('exportZip') }}</a></div>
            <template v-if="hasActivity">
              <h3>{{ t('scormTitle') }}</h3>
              <p class="hint">{{ t('scormIntro') }}</p>
              <div class="actions"><a class="button secondary" :href="`/api/projects/${id}/export.scorm.zip`"><AppIcon name="graduation-cap" :size="18" />{{ t('scormDownload') }}</a></div>
              <details><summary>{{ t('scormHowTo') }}</summary><ol class="steps-list">
                <li>{{ t('scormStep1') }}</li><li>{{ t('scormStep2') }}</li><li>{{ t('scormStep3') }}</li><li>{{ t('scormStep4') }}</li></ol></details>
            </template>
            <div v-if="pairs === 'tarjetas'">
              <h3>{{ t('cardsTitle') }}</h3>
              <p class="hint">{{ t('cardsIntro') }}</p>
              <div class="actions"><a class="button secondary" :href="`/api/projects/${id}/export.cards.pdf`"><AppIcon name="layers" :size="18" />{{ t('cardsPdf') }}</a>
                <a class="button secondary" :href="`/api/projects/${id}/export.cards.html`">HTML</a></div>
            </div>
            <PaperGames v-if="pairs" :project-id="id" />
            <ConvertToFicha v-if="convertible" :project-id="id" :exists="hasFicha"
              @converted="filesStore.load(id); refreshWorkspace()" />
            <h3>{{ t('classMaterials') }}</h3>
            <MaterialsPanel :project-id="id" :refresh-key="contentKey" embedded />
          </div>
          <div v-show="tab === 'tools'" id="pane-tools" role="tabpanel" aria-labelledby="tab-tools" class="card">
            <h2 class="sr-only">{{ t('moreTools') }}</h2>
            <div class="tool-nav" role="group" :aria-label="t('moreTools')">
              <button v-for="item in tools" :key="item.id" type="button" :aria-pressed="tool === item.id" @click="tool = item.id">
                <AppIcon :name="item.icon" :size="16" />{{ item.label }}</button>
            </div>
            <SourcesPanel v-if="tool === 'sources'" :project-id="id" embedded @changed="sourcesVersion += 1" />
            <AssetsPanel v-else-if="tool === 'images'" :project-id="id" embedded />
            <AudioPanel v-else-if="tool === 'audio'" :project-id="id" @changed="viewer?.show()" />
            <DuaPanel v-else-if="tool === 'dua'" :project-id="id" :refresh-key="contentKey" :auto-apply="mode === 'teacher'" :can-generate="canGenerate" embedded @changed="generated" />
            <HistoryPanel v-else-if="tool === 'history'" :project-id="id" embedded @restored="refreshWorkspace" />
            <CapabilitiesPanel v-else-if="tool === 'capabilities'" :project-id="id" embedded />
            <div v-else-if="tool === 'prompt'" class="prompt-bridge">
              <h3>{{ t('promptBridgeTitle') }}</h3>
              <p>{{ t('promptBridgeText') }}</p>
              <a class="button" :href="PROMPT_APP_URL" target="_blank" rel="noopener noreferrer">{{ t('promptBridgeOpen') }}</a>
            </div>
            <form v-else class="form-grid" @submit.prevent="detailsDirty && saveProject()">
              <label class="full">{{ t('projectTitle') }}<input v-model="title" required maxlength="160" /></label>
              <label class="full">{{ t('description') }}<textarea v-model="description" maxlength="5000" rows="3" /></label>
              <div class="actions full"><button type="submit" :aria-disabled="!detailsDirty">{{ t('saveProject') }}</button><span role="status">{{ status }}</span>
                <button type="button" class="secondary" @click="duplicate"><AppIcon name="copy" :size="18" />{{ t('duplicateProject') }}</button>
                <button type="button" class="danger" @click="remove"><AppIcon name="trash-2" :size="18" />{{ t('deleteProject') }}</button></div>
              <p class="hint full">{{ t('duplicateHint') }}</p>
            </form>
          </div>
        </div>
        <div v-show="wide || tab === 'preview'" id="pane-preview" :role="wide ? undefined : 'tabpanel'" :aria-labelledby="wide ? undefined : 'tab-preview'" class="viewer-column">
          <ProjectViewer ref="viewer" :project-id="id" :refresh-key="contentKey" />
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.steps-list { padding-left: 1.3rem; } .steps-list li { margin: .3rem 0; }
.mode-hint { margin: -.5rem 0 1rem; }
.project-bar .button.icon-only { min-width: 42px; padding: .5rem; }
</style>
