<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { locale, t, type Locale } from '../i18n'
import { LEVELS } from '../services/levels'
import {
  MAX_INSTRUCTIONS,
  PROMPT_APP_URL,
  bridgeMetaFromHash,
  bridgeOptionsFromHash,
  clearPendingPrompt,
  decodePromptPayload,
  eduCreaTypeForPrompt,
  paramsFromHash,
  payloadFromHash,
  peekPendingHandoff,
  storePendingPrompt,
  templateFromHash,
} from '../services/promptBridge'
import { applyTemplate, listTemplates, type TemplateInfo } from '../services/templates'
import { useAuthStore } from '../stores/auth'
import { useFilesStore } from '../stores/files'
import { useProjectsStore } from '../stores/projects'

const router = useRouter()
const auth = useAuthStore()
const projects = useProjectsStore()
const files = useFilesStore()
const templates = ref<TemplateInfo[]>([])
const promptTemplate = ref('')
const proposedType = computed(() => eduCreaTypeForPrompt(promptTemplate.value))
const instructions = ref('')
const title = ref(t('promptBridgeDefaultTitle'))
const type = ref('situacion')
const language = ref<Locale>(locale.value)
const level = ref('primaria')
const loading = ref(true)
const empty = ref(false)
const error = ref('')
const templatesError = ref('')
const busy = ref(false)
const typeTouched = ref(false)
const noMatch = ref(false)
const params = ref('')
const canCreate = computed(() => !busy.value && !!title.value.trim() && !!instructions.value.trim())
const templateName = (item: TemplateInfo) => item.names[locale.value]

onMounted(async () => {
  const hash = window.location.hash
  const payload = payloadFromHash(hash)
  let brief = payload ? await decodePromptPayload(payload) : null
  if (brief) params.value = paramsFromHash(hash)
  else if (!payload) {
    // Back from signing in, or a reload: the address no longer carries the brief.
    const pending = peekPendingHandoff()
    if (pending) { brief = pending.text; params.value = pending.params }
  }
  if (brief) {
    const meta = bridgeMetaFromHash(params.value)
    if (meta.language) language.value = meta.language as Locale
    if (meta.level) level.value = meta.level
    promptTemplate.value = templateFromHash(params.value)
    instructions.value = brief
    storePendingPrompt(brief, params.value)
    // Through the router: signing in returns to its current path, and one with the brief inside would be rejected as too long.
    await router.replace({ path: '/eduprompt' })
  } else {
    empty.value = true
    if (payload) error.value = t('promptBridgeInvalid')
  }
  loading.value = false
  if (!brief) return
  try {
    templates.value = await listTemplates()
    if (!typeTouched.value) {
      if (proposedType.value) type.value = proposedType.value
      else if (promptTemplate.value) { type.value = 'libre'; noMatch.value = true }
    }
  } catch (cause) {
    templatesError.value = cause instanceof Error ? cause.message : t('error')
    if (!typeTouched.value) {
      if (proposedType.value) type.value = proposedType.value
      else if (promptTemplate.value) { type.value = 'libre'; noMatch.value = true }
      else type.value = 'situacion'
    }
  }
})

async function create() {
  if (!canCreate.value) return
  error.value = ''
  busy.value = true
  let projectId = ''
  try {
    const project = await projects.create(title.value.trim(), '')
    projectId = project.id
    const brief = {
      title: title.value.trim(), language: language.value, level: level.value,
      instructions: instructions.value.trim(),
      accessibility: { large_text: false, high_contrast: false },
    }
    if (type.value === 'situacion') {
      await files.create(project.id, 'activity.json', JSON.stringify({ kind: 'situacion', ...brief, sessions: 4 }, null, 2) + '\n')
    } else if (type.value === 'libre') {
      await files.create(project.id, 'activity.json', JSON.stringify({ kind: 'actividad', ...brief }, null, 2) + '\n')
    } else {
      await applyTemplate(project.id, type.value, { ...brief, ...bridgeOptionsFromHash(params.value, type.value) }, auth.csrf)
    }
    clearPendingPrompt()
    await router.push(`/projects/${project.id}`)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : t('error')
    if (projectId) await projects.remove(projectId).catch(() => undefined)
  } finally { busy.value = false }
}
</script>

<template>
  <section class="page landing-page">
    <p v-if="loading" role="status">{{ t('promptBridgeReceiving') }}</p>
    <div v-else-if="empty" class="card landing-card">
      <p class="eyebrow">EduTicTac Prompt</p>
      <h1>{{ t('promptBridgeLandingTitle') }}</h1>
      <p>{{ error || t('promptBridgeEmpty') }}</p>
      <div class="actions">
        <a class="button" :href="PROMPT_APP_URL" target="_blank" rel="noopener noreferrer">{{ t('promptBridgeOpen') }}</a>
        <RouterLink class="secondary" to="/projects">{{ t('promptBridgeBackProjects') }}</RouterLink>
      </div>
    </div>
    <template v-else>
      <div class="page-head">
        <div><p class="eyebrow">EduTicTac Prompt</p><h1>{{ t('promptBridgeLandingTitle') }}</h1>
          <p>{{ t('promptBridgeLandingLead') }}</p></div>
        <RouterLink class="secondary" to="/projects">{{ t('promptBridgeBackProjects') }}</RouterLink>
      </div>
      <div class="card create-card landing-card">
        <form class="form-grid details-form" @submit.prevent="create">
          <label class="full">{{ t('activityTitle') }}<input v-model="title" required maxlength="160" :placeholder="t('titlePlaceholder')" /></label>
          <label>{{ t('promptBridgeWhatCreate') }}<select v-model="type" @change="typeTouched = true">
            <option value="situacion">{{ t('kindSituationShort') }}</option>
            <option value="libre">{{ t('blankProject') }}</option>
            <option v-for="item in templates" :key="item.id" :value="item.id">{{ templateName(item) }}</option>
          </select>
            <small v-if="proposedType && type === proposedType" class="hint">{{ t('promptBridgeTypeProposed') }}</small>
            <small v-else-if="noMatch && type === 'libre'" class="hint">{{ t('promptBridgeNoMatch') }}</small></label>
          <label>{{ t('language') }}<select v-model="language">
            <option value="es">{{ t('languageSpanish') }}</option><option value="ca">{{ t('languageCatalan') }}</option><option value="va">{{ t('languageValencian') }}</option><option value="en">{{ t('languageEnglish') }}</option>
          </select></label>
          <label>{{ t('educationLevel') }}<select v-model="level">
            <option v-for="item in LEVELS" :key="item.value" :value="item.value">{{ t(item.label) }}</option></select></label>
          <div class="actions full"><button type="submit" :disabled="!canCreate">{{ busy ? t('creating') : t('createAndOpen') }}</button>
            <span class="hint">{{ t('promptBridgeAiHint') }}</span></div>
          <p v-if="error" role="alert" class="full">{{ error }}</p>
          <p v-if="templatesError" class="hint full">{{ templatesError }}</p>
          <details class="full"><summary>{{ t('promptBridgeBrief') }} ({{ instructions.length }})</summary>
            <p class="hint">{{ t('promptBridgeBriefHint') }}</p>
            <textarea v-model="instructions" :maxlength="MAX_INSTRUCTIONS" rows="12" />
          </details>
        </form>
      </div>
    </template>
  </section>
</template>

<style scoped>
.landing-page { max-width: 880px; margin: 0 auto; }
.landing-card { padding: 1.2rem; }
.landing-card textarea { width: 100%; font: inherit; }
.landing-card details { margin-top: .4rem; }
</style>
