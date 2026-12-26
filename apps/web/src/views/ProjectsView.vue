<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { guideText, guideUi } from '../i18n/guideUi'
import { locale, t } from '../i18n'
import { applyTemplate, INFOGRAPHIC_PATH, infographicTemplate, listTemplates, type TemplateGroup, type TemplateInfo } from '../services/templates'
import { useAuthStore } from '../stores/auth'
import { useFilesStore } from '../stores/files'
import { useProjectsStore } from '../stores/projects'
import AppIcon from '../components/AppIcon.vue'
import BetaInvite from '../components/BetaInvite.vue'
import InspirePanel from '../components/InspirePanel.vue'
import ProjectLibrary from '../components/ProjectLibrary.vue'
import IncludedAiQuota from '../components/IncludedAiQuota.vue'
import { tabFromKey } from '../services/tabKeys'
import { fillInstructions, parseBridgeQuery, takePendingPrompt } from '../services/promptBridge'

// Open the selected draft directly; the brief is completed only in the editor.
type GroupId = TemplateGroup | 'other'
type Choice = { id: string; kind: 'plantilla' | 'situacion' | 'libre'; name: string; description: string; icon: string; group: GroupId; reading?: boolean }
const GROUP_LABELS = { quick: 'groupQuick', games: 'groupGames', reading: 'groupReading', docs: 'groupDocs', other: 'groupOther' } as const
const GROUP_ORDER: GroupId[] = ['quick', 'games', 'reading', 'docs', 'other']
// Fallback for an API started before the grouped catalog existed: never hide a template because `group` is missing.
const TEMPLATE_GROUPS: Record<string, GroupId> = {
  bateria: 'quick', cuestionario: 'quick', verdadero_falso: 'quick', huecos: 'quick',
  sopa_letras: 'games', crucigrama: 'games', emparejar: 'games', ordenar: 'games', tarjetas: 'games', clasificar: 'games',
  lectura: 'reading', escucha: 'reading', infografia: 'docs', ficha: 'docs', calculo: 'docs',
}
const ICONS: Record<string, string> = { sopa_letras: 'puzzle', crucigrama: 'puzzle', escucha: 'music', verdadero_falso: 'circle-help', huecos: 'file-text', cuestionario: 'circle-help', bateria: 'list-ordered', emparejar: 'puzzle', ordenar: 'list-ordered', tarjetas: 'layers', clasificar: 'shapes', lectura: 'book-open', infografia: 'palette', ficha: 'file-text', calculo: 'calculator', situacion: 'graduation-cap', libre: 'file-plus' }
const auth = useAuthStore()
const projects = useProjectsStore()
const files = useFilesStore()
const router = useRouter()
const route = useRoute()
const templates = ref<TemplateInfo[]>([])
const choice = ref<Choice | null>(null)
const busy = ref(false)
const instructions = ref('')
// Handoff from EduTicTac Prompt: open the guided creation and help paste the prompt into the brief.
const fromPrompt = ref(false)
const received = ref(false)
const bridgeMessage = ref('')
const bridgeError = ref('')
const error = ref('')
const loaded = ref(false)
// The address says which tab is open (?nuevo=1, ?inspira=1), so links, reloads and the back button work.
type TabId = 'mine' | 'new' | 'inspire'
const QUERIES: Record<TabId, Record<string, string>> = { mine: {}, new: { nuevo: '1' }, inspire: { inspira: '1' } }
const tab = computed<TabId>(() => route.query.inspira === '1' ? 'inspire'
  : route.query.nuevo === '1' || (loaded.value && !projects.items.length) ? 'new' : 'mine')
const tabs = computed(() => [
  { id: 'mine' as const, icon: 'folder', label: t('projects'), disabled: loaded.value && !projects.items.length },
  { id: 'new' as const, icon: 'plus', label: t('newProject'), disabled: false },
  { id: 'inspire' as const, icon: 'lightbulb', label: t('inspire'), disabled: false },
])
// On a phone the tabs do not all fit: keep the open one in sight.
watch([tab, loaded], async ([next]) => {
  await nextTick()
  const open = document.getElementById(`tab-${next}`), list = open?.parentElement
  if (!open || !list) return
  // Not scrollIntoView: the browser would start the Tab order there, after the skip link and the menu.
  const box = open.getBoundingClientRect(), frame = list.getBoundingClientRect()
  list.scrollLeft += box.left + box.width / 2 - (frame.left + frame.width / 2)
}, { immediate: true })
async function openTab(next: TabId) {
  if (next !== tab.value) await router.push({ path: '/projects', query: QUERIES[next] })
}
async function onTabKey(event: KeyboardEvent) {
  const usable = tabs.value.filter(item => !item.disabled)
  const target = tabFromKey(event, usable.findIndex(item => item.id === tab.value), usable.length)
  if (target === null) return
  const next = usable[target]!.id
  await openTab(next); await nextTick()
  document.getElementById(`tab-${next}`)?.focus()
}
const kinds = computed(() => Object.fromEntries(choices.value.map(({ id, name, icon }) => [id, { name, icon }])))

const choices = computed<Choice[]>(() => [
  ...templates.value.map(item => ({ id: item.id, kind: 'plantilla' as const, name: item.names[locale.value], description: item.descriptions[locale.value], icon: ICONS[item.id] ?? 'layout-template', group: item.group ?? TEMPLATE_GROUPS[item.id] ?? 'docs' })),
  // The printable worksheet with its reading option already on, so that it is found under «Reading».
  ...(templates.value.some(item => item.id === 'ficha') ? [{ id: 'comprension', kind: 'plantilla' as const, name: t('readingWorksheet'), description: t('readingWorksheetDescription'), icon: 'book-open', group: 'reading' as const, reading: true }] : []),
  { id: 'situacion', kind: 'situacion', name: t('kindSituationShort'), description: t('kindSituationDescription'), icon: ICONS.situacion, group: 'other' },
  { id: 'libre', kind: 'libre', name: t('blankProject'), description: t('blankProjectDescription'), icon: ICONS.libre, group: 'other' },
])
const choiceGroups = computed(() => GROUP_ORDER
  .map(group => ({ id: group, title: GROUP_LABELS[group], items: choices.value.filter(item => item.group === group) }))
  .filter(group => group.items.length > 0))

onMounted(async () => {
  const bridge = parseBridgeQuery(route.query as Record<string, unknown>)
  fromPrompt.value = bridge.fromPrompt
  if (bridge.fromPrompt) {
    const pending = takePendingPrompt()
    if (pending) { instructions.value = pending; received.value = true }
    else if (route.query.handoff === 'invalid') bridgeError.value = t('promptBridgeInvalid')
  }
  if (bridge.openCreate || bridge.fromPrompt) router.replace({ path: '/projects', query: bridge.openCreate ? { nuevo: '1' } : {} })
  if (!auth.user) { router.replace('/explore'); return }
  // Each on its own: a problem with the templates must not hide the projects.
  const results = await Promise.allSettled([
    listTemplates().then(items => { templates.value = items }),
    projects.load().then(() => { loaded.value = true }),
  ])
  const failed = results.find(result => result.status === 'rejected')
  if (failed) error.value = failed.reason instanceof Error ? failed.reason.message : t('error')
})
async function pick(item: Choice) {
  if (busy.value) return
  choice.value = item
  await create()
}
async function pasteFromClipboard() {
  bridgeMessage.value = ''; bridgeError.value = ''
  try {
    const result = fillInstructions(await navigator.clipboard.readText())
    if (!result.ok) {
      if (result.reason === 'too_long') bridgeError.value = t('promptBridgeTooLong')
      return
    }
    instructions.value = result.text
    received.value = true
    bridgeMessage.value = t('promptBridgePasted')
  } catch {
    bridgeError.value = t('promptBridgeNoClipboard')
  }
}
async function create() {
  if (!choice.value) return
  error.value = ''; busy.value = true
  let projectId = ''
  try {
    const project = await projects.create(choice.value.name, '')
    projectId = project.id
    const brief = { title: choice.value.name, language: locale.value, level: 'primaria', instructions: instructions.value.trim(),
      accessibility: { large_text: false, high_contrast: false } }
    if (choice.value.kind === 'plantilla') {
      await applyTemplate(project.id, choice.value.reading ? 'ficha' : choice.value.id, choice.value.reading ? { ...brief, reading: true } : brief, auth.csrf)
      if (choice.value.id === 'infografia') {
        const html = infographicTemplate(brief.title, brief.language)
        const htmlLang = brief.language === 'va' ? 'ca-ES-valencia' : brief.language
        await files.create(project.id, INFOGRAPHIC_PATH, html.replace('<html lang="es">', `<html lang="${htmlLang}">`))
      }
    } else if (choice.value.kind === 'situacion' || instructions.value.trim()) {
      await files.create(project.id, 'activity.json', JSON.stringify({
        kind: choice.value.kind === 'situacion' ? 'situacion' : 'actividad', ...brief,
        ...(choice.value.kind === 'situacion' ? { sessions: 4 } : {}),
      }, null, 2) + '\n')
    }
    await router.push(`/projects/${project.id}`)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : t('error')
    if (projectId) await projects.remove(projectId).catch(() => undefined)  // do not leave a half-created project
  } finally { busy.value = false }
}
</script>

<template>
  <section>
    <div class="page-head"><div><h1>{{ t('projects') }}</h1><p>{{ t('welcome') }} <RouterLink to="/guia">{{ guideText(guideUi.title, locale) }}</RouterLink></p></div></div>
    <IncludedAiQuota v-if="auth.user" />
    <BetaInvite explain />
    <p v-if="error" role="alert">{{ error }}</p>
    <div class="tabbar" role="tablist" :aria-label="t('projects')">
      <button v-for="item in tabs" :id="`tab-${item.id}`" :key="item.id" type="button" role="tab" :aria-selected="tab === item.id"
        :aria-controls="`pane-${item.id}`" :tabindex="tab === item.id ? 0 : -1" :disabled="item.disabled"
        @click="openTab(item.id)" @keydown="onTabKey"><AppIcon :name="item.icon" :size="18" />{{ item.label }}
        <span v-if="item.id === 'mine' && projects.items.length" class="count">{{ projects.items.length }}</span></button>
    </div>
    <div v-if="tab === 'mine'" id="pane-mine" role="tabpanel" aria-labelledby="tab-mine"><ProjectLibrary v-if="loaded" :kinds="kinds" /></div>
    <div v-else-if="tab === 'inspire'" id="pane-inspire" role="tabpanel" aria-labelledby="tab-inspire"><InspirePanel :kinds="kinds" /></div>
    <section v-else id="pane-new" class="card create-card" role="tabpanel" aria-labelledby="tab-new">
      <h2>{{ t('createGuided') }}</h2>
      <ol class="stepper" :aria-label="t('steps')">
        <li class="step current" aria-current="step"><span class="num">1</span>{{ t('stepChoose') }}</li>
        <li aria-hidden="true"><AppIcon name="chevron-right" :size="16" /></li>
        <li class="step"><span class="num">2</span>{{ t('stepDetails') }}</li>
        <li aria-hidden="true"><AppIcon name="chevron-right" :size="16" /></li>
        <li class="step"><span class="num">3</span>{{ t('stepGenerate') }}</li>
      </ol>
      <div v-if="fromPrompt" class="notice">
        <strong>{{ t('promptBridgeIncoming') }}</strong>
        <p>{{ received ? t('promptBridgeReceived') : t('promptBridgeDocumentHint') }}</p>
        <button v-if="!received" type="button" class="secondary" :disabled="busy" @click="pasteFromClipboard">{{ t('promptBridgePaste') }}</button>
        <p v-if="bridgeMessage" role="status">{{ bridgeMessage }}</p>
        <p v-if="bridgeError" role="alert">{{ bridgeError }}</p>
      </div>
      <p role="status">{{ busy ? t('creating') : '' }}</p>
      <div v-for="group in choiceGroups" :key="group.id" class="choice-group">
        <h3>{{ t(group.title) }}</h3>
        <ul class="choice-grid">
          <li v-for="item in group.items" :key="item.id">
            <button type="button" class="choice" :disabled="busy" :aria-pressed="choice?.id === item.id" @click="pick(item)">
              <span class="choice-icon"><AppIcon :name="item.icon" :size="24" /></span>
              <strong>{{ item.name }}</strong><span>{{ item.description }}</span></button>
          </li>
        </ul>
      </div>
    </section>
  </section>
</template>

<style scoped>
.stepper { list-style: none; padding: 0; }
.tabbar { margin-top: 1.4rem; }
@media (max-width: 500px) { .tabbar button { padding-inline: .5rem; } }
</style>
