<script setup lang="ts">
import IncludedAiQuota from './IncludedAiQuota.vue'
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { locale, t } from '../i18n'
import { apiMessage } from '../i18n/apiErrors'
import { LEVELS, courseExample } from '../services/levels'
import { changeProposal, type Proposal, AiError, streamTeacherAction } from '../services/ai'
import { useAuthStore } from '../stores/auth'
import { useFilesStore, type ProjectFile } from '../stores/files'
import { listTemplates, regenerateCalc, templateStatus, updateTemplateEngine, type TemplateInfo } from '../services/templates'
import StartingMaterial from './StartingMaterial.vue'
import BriefImages from './BriefImages.vue'
import AudioPanel from './AudioPanel.vue'
import IllustratePanel from './IllustratePanel.vue'
import AiProgress from './AiProgress.vue'
import { creationTask, estimateWait, timeOperation, waitText } from '../services/waitTime'
import { choiceBody } from '../services/aiChoice'
import { describeAiError, useAiProgress } from '../services/aiProgress'
import { knownProposals, savedAfterCancelling } from '../services/cancelled'
import { MAX_INSTRUCTIONS } from '../services/promptBridge'

const props = defineProps<{ projectId: string }>()
const emit = defineEmits<{ generated: []; openMaterials: []; resourceChanged: []; saved: []; proposalsChanged: [] }>()
const auth = useAuthStore()
const generating = ref(false)
const generated = defineModel<boolean>('ready', { default: false })
const needsProvider = ref(false)
const lastProposal = ref<Proposal | null>(null)
const missingSections = ref<string[]>([])
const cancelling = ref(false)  // cancelled, looking for what the server kept
const keptAfterCancel = ref(false)
const files = useFilesStore()
type Activity = { kind: 'actividad' | 'situacion' | 'ficha'; title: string; instructions: string; language: string; level: string;
  activity_type: string; accessibility: { large_text: boolean; high_contrast: boolean; font: PrintFont }; answer_key: boolean
  exercise_types: ExerciseType[]; exercise_count: number | null; levels: 1 | 3; reading: boolean
  calc_ops: CalcOp[]; calc_digits: number; calc_count: number; calc_problems: number
  calc_format: CalcFormat; calc_carry: CalcCarry; calc_remainder: boolean; calc_multiplier: 1 | 2
  area: string; course: string; sessions: number; context: string; challenge: string; final_product: string;
  evaluation: string; diversity: string }
const defaults: Activity = { kind: 'actividad', title: '', instructions: '', language: 'es', level: 'primaria',
  activity_type: 'cuestionario', accessibility: { large_text: false, high_contrast: false, font: 'normal' }, answer_key: false, exercise_types: [], exercise_count: null, levels: 1, reading: false,
  calc_ops: ['add', 'sub'], calc_digits: 2, calc_count: 12, calc_problems: 3,
  calc_format: 'line', calc_carry: 'any', calc_remainder: false, calc_multiplier: 1,
  area: '', course: '', sessions: 4, context: '', challenge: '', final_product: '', evaluation: '', diversity: '' }
const activity = ref<Activity>(structuredClone(defaults))
const baseline = ref(JSON.stringify(defaults))
const original = ref<Record<string, unknown>>({})
const file = ref<ProjectFile | null>(null)
const error = ref('')
const success = ref('')
const blocked = ref(false)
const loading = ref(true)
const dirty = computed(() => JSON.stringify(activity.value) !== baseline.value)
const templates = ref<TemplateInfo[]>([])
const template = computed(() => templates.value.find(item => item.id === original.value.template) ?? null)
// Exercise types of a printable worksheet (same ids as the API's FICHA_EXERCISES).
const PRINT_FONTS = ['normal', 'cursive', 'dyslexia'] as const
type PrintFont = typeof PRINT_FONTS[number]
const EXERCISE_TYPES = ['choice', 'true_false', 'gap', 'order', 'match', 'classify', 'open', 'calc'] as const
type ExerciseType = typeof EXERCISE_TYPES[number]
// Calculation worksheet («calculo» template): the API generates the operations from these settings.
const CALC_OPS = ['add', 'sub', 'mul', 'div', 'mixed'] as const
type CalcOp = typeof CALC_OPS[number]
const CALC_FORMATS = ['line', 'column'] as const
type CalcFormat = typeof CALC_FORMATS[number]
const CALC_CARRIES = ['any', 'with', 'without'] as const
type CalcCarry = typeof CALC_CARRIES[number]
const isCalc = computed(() => original.value.template === 'calculo')
const calcKey = (value: Activity) => JSON.stringify([value.calc_ops, value.calc_digits, value.calc_count,
  value.calc_format, value.calc_carry, value.calc_remainder, value.calc_multiplier])
const calcBusy = ref(false)
async function newOperations(fresh: boolean) {
  if (calcBusy.value) return
  calcBusy.value = true; error.value = ''
  try { await regenerateCalc(props.projectId, auth.csrf, fresh); success.value = t('calcUpdated'); emit('generated') }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { calcBusy.value = false }
}
const documentKind = computed(() => activity.value.kind === 'situacion' || activity.value.kind === 'ficha')
// «Desarrollar por secciones»: canonical (API) names with the title in the document language.
const SECTIONS = ['Datos de la situación', 'Contexto y justificación', 'Reto y producto final',
  'Competencias específicas y criterios de evaluación', 'Saberes básicos', 'Secuencia de sesiones', 'Evaluación',
  'Atención a la diversidad (DUA)', 'Materiales y recursos']
const SECTIONS_VA = ['Dades de la situació', 'Context i justificació', 'Repte i producte final',
  "Competències específiques i criteris d'avaluació", 'Sabers bàsics', 'Seqüència de sessions', 'Avaluació',
  'Atenció a la diversitat (DUA)', 'Materials i recursos']
const SECTIONS_EN = ['Situation data', 'Context and justification', 'Challenge and final product',
  'Specific competences and assessment criteria', 'Basic knowledge', 'Session sequence', 'Assessment',
  'Attention to diversity (UDL)', 'Materials and resources']
const sectionTitle = (index: number) => (activity.value.language === 'va' || activity.value.language === 'ca' ? SECTIONS_VA
  : activity.value.language === 'en' ? SECTIONS_EN : SECTIONS)[index]
const hasSituation = computed(() => files.items.some(item => item.path === 'situacion.md'))
const chosenSections = ref<string[]>([])
const sectionNote = ref('')
const sectionRequest = ref<{ sections?: string[]; request?: string }>({})
async function developSections() {
  if (!chosenSections.value.length) { error.value = t('chooseSections'); return }
  sectionRequest.value = { sections: [...chosenSections.value], request: sectionNote.value.trim() }
  await generateFirstVersion()
}
const problems = ref<string[]>([])
const unsupported = ref(false)
const { progress, reset: resetProgress, track: trackProgress } = useAiProgress()
let controller: AbortController | null = null
const engineOutdated = ref(false)
async function updateEngine() {
  try { await updateTemplateEngine(props.projectId, auth.csrf); engineOutdated.value = false; success.value = t('engineUpdated'); emit('generated') }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
}
const verified = defineModel<number>('verified', { default: 0 })
// The project was renamed from its settings, which also renames the brief: take the new name and file version, keep the
// rest of the unsaved changes.
async function renamed() {
  if (!file.value) return
  file.value = await files.get(props.projectId, file.value.id)
  const title = String((JSON.parse(file.value.content) as { title?: unknown }).title ?? '')
  original.value = { ...original.value, title }
  activity.value.title = title
  baseline.value = JSON.stringify({ ...JSON.parse(baseline.value) as Activity, title })
}
defineExpose({ hasUnsavedChanges: () => dirty.value, renamed, proposalDecided })

onMounted(async () => {
  try {
    await files.load(props.projectId)
    templates.value = await listTemplates().catch(() => [])
    engineOutdated.value = (await templateStatus(props.projectId).catch(() => ({ outdated: [] as string[] }))).outdated.length > 0
    const summary = files.items.find(item => item.path === 'activity.json')
    if (summary) {
      file.value = await files.get(props.projectId, summary.id)
      const parsed: unknown = file.value.content.trim() ? JSON.parse(file.value.content) : {}
      if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) throw new Error(t('invalidActivity'))
      original.value = parsed as Record<string, unknown>
      const source = original.value
      const accessibility = typeof source.accessibility === 'object' && source.accessibility !== null
        ? source.accessibility as Record<string, unknown> : {}
      activity.value = {
        kind: source.kind === 'situacion' || source.kind === 'ficha' ? source.kind : 'actividad',
        title: typeof source.title === 'string' ? source.title : '',
        instructions: typeof source.instructions === 'string' ? source.instructions : '',
        language: typeof source.language === 'string' ? source.language : 'es',
        level: typeof source.level === 'string' ? source.level : 'primaria',
        activity_type: typeof source.activity_type === 'string' ? source.activity_type : 'cuestionario',
        accessibility: { large_text: accessibility.large_text === true, high_contrast: accessibility.high_contrast === true,
          font: PRINT_FONTS.includes(accessibility.font as PrintFont) ? accessibility.font as PrintFont : 'normal' },
        answer_key: source.answer_key === true,
        exercise_types: Array.isArray(source.exercise_types)
          ? source.exercise_types.filter((kind): kind is ExerciseType => (EXERCISE_TYPES as readonly unknown[]).includes(kind)) : [],
        exercise_count: typeof source.exercise_count === 'number' ? source.exercise_count : null,
        levels: source.levels === 3 ? 3 : 1,
        reading: source.reading === true,
        calc_ops: Array.isArray(source.calc_ops) && source.calc_ops.some(op => (CALC_OPS as readonly unknown[]).includes(op))
          ? source.calc_ops.filter((op): op is CalcOp => (CALC_OPS as readonly unknown[]).includes(op)) : ['add', 'sub'],
        calc_digits: typeof source.calc_digits === 'number' ? source.calc_digits : 2,
        calc_count: typeof source.calc_count === 'number' ? source.calc_count : 12,
        calc_problems: typeof source.calc_problems === 'number' ? source.calc_problems : 3,
        calc_format: source.calc_format === 'column' ? 'column' : 'line',
        calc_carry: CALC_CARRIES.includes(source.calc_carry as CalcCarry) ? source.calc_carry as CalcCarry : 'any',
        calc_remainder: source.calc_remainder === true,
        calc_multiplier: source.calc_multiplier === 2 ? 2 : 1,
        area: typeof source.area === 'string' ? source.area : '',
        course: typeof source.course === 'string' ? source.course : '',
        sessions: typeof source.sessions === 'number' ? source.sessions : 4,
        context: typeof source.context === 'string' ? source.context : '',
        challenge: typeof source.challenge === 'string' ? source.challenge : '',
        final_product: typeof source.final_product === 'string' ? source.final_product : '',
        evaluation: typeof source.evaluation === 'string' ? source.evaluation : '',
        diversity: typeof source.diversity === 'string' ? source.diversity : '',
      }
      baseline.value = JSON.stringify(activity.value)
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : t('error')
    blocked.value = true
  } finally { loading.value = false }
})

async function save() {
  error.value = ''; success.value = ''
  const saved: Record<string, unknown> = { ...original.value, ...activity.value,
    accessibility: { ...(typeof original.value.accessibility === 'object' && original.value.accessibility !== null
      ? original.value.accessibility as Record<string, unknown> : {}), ...activity.value.accessibility },
    // An emptied number input gives '': store «let the AI decide» as null.
    exercise_count: Number.isInteger(activity.value.exercise_count) ? activity.value.exercise_count : null,
  }
  // Calculation settings only belong to calculation worksheets; the worksheet fields not to interactive activities.
  if (!isCalc.value) for (const key of ['calc_ops', 'calc_digits', 'calc_count', 'calc_problems', 'calc_format', 'calc_carry', 'calc_remainder', 'calc_multiplier']) delete saved[key]
  if (activity.value.kind !== 'ficha') for (const key of ['answer_key', 'exercise_types', 'exercise_count']) delete saved[key]
  if (activity.value.kind !== 'ficha' || isCalc.value || activity.value.levels !== 3) delete saved.levels
  if (activity.value.kind !== 'ficha' || isCalc.value || !activity.value.reading) delete saved.reading
  const content = JSON.stringify(saved, null, 2) + '\n'
  try {
    file.value = file.value
      ? await files.save(props.projectId, file.value, content)
      : await files.create(props.projectId, 'activity.json', content)
    const calcChanged = isCalc.value && calcKey(JSON.parse(baseline.value) as Activity) !== calcKey(activity.value)
    original.value = JSON.parse(content) as Record<string, unknown>
    baseline.value = JSON.stringify(activity.value)
    generated.value = false; needsProvider.value = false
    if (calcChanged) await newOperations(false)
    if (template.value?.kind === 'interactiva') emit('resourceChanged')
    success.value = t('saved')
    emit('saved')
  } catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
}
function showProposal(proposal: Proposal): boolean {
  lastProposal.value = proposal
  missingSections.value = proposal.grounding?.sections_missing ?? []
  problems.value = proposal.grounding?.template_problems ?? []
  unsupported.value = proposal.grounding?.mode === 'sources_only' && !proposal.grounding.supported
  verified.value = proposal.grounding?.verified ?? 0
  const applied = proposal.status === 'applied'  // the model only changes when the parent renders
  generated.value = applied
  emit('proposalsChanged')
  return applied
}
// Applied, rejected or undone in the assistant: the notice here must not offer to apply it any more.
function proposalDecided(id: string) {
  if (lastProposal.value?.id !== id) return
  lastProposal.value = null; keptAfterCancel.value = false; missingSections.value = []; problems.value = []; unsupported.value = false
}
async function applyAnyway() {
  if (!lastProposal.value) return
  error.value = ''; generating.value = true
  try {
    const applied = showProposal(await changeProposal(props.projectId, lastProposal.value.id, 'apply', auth.csrf))
    if (applied) { emit('generated'); emit('openMaterials') }
  } catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { generating.value = false }
}
const task = computed(() => creationTask({ kind: activity.value.kind, template: original.value.template }, sectionRequest.value.sections ?? []))
const wait = computed(() => estimateWait(task.value))
const running = ref<ReturnType<typeof estimateWait>>(null)  // fixed at the start: it must not change while it runs
async function generateFirstVersion() {
  if (dirty.value) { error.value = t('saveBeforeGenerating'); return }
  error.value = ''; success.value = ''; needsProvider.value = false; generating.value = true; keptAfterCancel.value = false
  let known: Set<string> | null = null
  try {
    resetProgress(); controller = new AbortController(); running.value = wait.value
    known = await knownProposals(props.projectId)
    const finished = timeOperation(task.value)
    // Learning situations are written section by section (smaller answers, real progress, partial retries).
    const proposal = activity.value.kind === 'situacion'
      ? await streamTeacherAction(props.projectId, 'sections', { ...choiceBody(), ...sectionRequest.value }, auth.csrf, controller.signal, trackProgress)
      : await streamTeacherAction(props.projectId, 'from-brief', choiceBody(), auth.csrf, controller.signal, trackProgress)
    const applied = showProposal(proposal)
    if (applied) finished()
    if (applied) { emit('generated'); if (documentKind.value) emit('openMaterials') }
  } catch (cause) {
    if (controller?.signal.aborted) { await recoverCancelled(known); return }
    const text = describeAiError(cause)
    needsProvider.value = /proveedor|modelo/i.test(text) && !(cause instanceof AiError)
    error.value = text
  } finally { generating.value = false; controller = null; sectionRequest.value = {} }
}
async function recoverCancelled(known: Set<string> | null) {
  cancelling.value = true
  const saved = await savedAfterCancelling(props.projectId, known)
  cancelling.value = false
  if (!saved) { error.value = t('generationCancelled'); return }
  if (showProposal(saved)) { emit('generated'); if (documentKind.value) emit('openMaterials') }
  else keptAfterCancel.value = true
}
</script>

<template>
  <IncludedAiQuota />
  <section class="teacher-panel">
    <h2>{{ t('teacherMode') }}</h2>
    <p>{{ t('teacherIntro') }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="success" role="status">{{ success }}</p>
    <p v-if="cancelling" role="status">{{ t('generationCancelling') }}</p>
    <AiProgress v-else-if="generating" :stage="progress.stage" :ai="progress.ai" :passages="progress.passages" :chars="progress.chars" :retry="progress.retry" :section="progress.section" :wait="running" />
    <div v-if="generating && !cancelling" class="actions"><button type="button" class="secondary" @click="controller?.abort()">{{ t('cancel') }}</button></div>
    <p v-if="generated" class="notice ok" role="status">{{ activity.kind === 'situacion' ? t('situationReady') : activity.kind === 'ficha' ? t('worksheetReady') : t('firstVersionReady') }}
      <button v-if="documentKind" type="button" class="secondary" @click="emit('openMaterials')">{{ t('openMaterials') }}</button></p>
    <p v-if="generated && verified" class="hint">{{ t('basedOnMaterial') }}: {{ verified }} {{ t('citationsVerified') }}</p>
    <div v-if="!generated && (keptAfterCancel || missingSections.length || problems.length || unsupported)" class="notice">
      <p :role="keptAfterCancel ? 'status' : undefined"><strong>{{ t(keptAfterCancel ? 'generationCancelledKept' : 'proposalNeedsReview') }}</strong></p>
      <p v-if="missingSections.length">{{ t('missingSections') }}: {{ missingSections.join(', ') }}</p>
      <p v-if="unsupported">{{ t('materialUnsupported') }}</p>
      <template v-if="problems.length"><p v-if="!keptAfterCancel">{{ t('templateProblems') }}</p><ul><li v-for="(item, index) in problems" :key="index">{{ apiMessage(item) }}</li></ul></template>
      <div class="actions"><button type="button" :disabled="generating" @click="applyAnyway">{{ t('applyAnyway') }}</button>
        <button type="button" class="secondary" :disabled="generating" @click="generateFirstVersion">{{ t('regenerateFirstVersion') }}</button></div>
    </div>
    <p v-if="engineOutdated" class="notice">{{ t('engineOutdated') }} <button type="button" class="secondary" @click="updateEngine">{{ t('engineUpdate') }}</button></p>
    <details v-if="activity.kind === 'situacion' && hasSituation && !generating" class="develop-sections">
      <summary>{{ t('developSections') }}</summary>
      <p class="hint">{{ t('developSectionsHint') }}</p>
      <div class="section-checks"><label v-for="(name, index) in SECTIONS" :key="name" class="check">
        <input v-model="chosenSections" type="checkbox" :value="name" />{{ sectionTitle(index) }}</label></div>
      <label>{{ t('developSectionsNote') }}<textarea v-model="sectionNote" rows="2" maxlength="1500" :placeholder="t('developSectionsPlaceholder')" /></label>
      <div class="actions"><button type="button" :disabled="!chosenSections.length || dirty" @click="developSections">{{ t('developSectionsRun') }}</button>
        <button type="button" class="ghost" @click="chosenSections = chosenSections.length === SECTIONS.length ? [] : [...SECTIONS]">{{ t('selectAll') }}</button></div>
    </details>
    <AudioPanel v-if="template?.id === 'escucha'" :project-id="projectId" @changed="generated = false; emit('resourceChanged')" />
    <form v-if="!loading && !blocked" class="form-grid" @submit.prevent="save">
      <p v-if="template" class="full notice ok"><strong>{{ t('templateLabel') }}: {{ template.names[locale] }}</strong> · {{ template.descriptions[locale] }}</p>
      <template v-else>
        <label class="full">{{ t('productionKind') }}<select v-model="activity.kind" :disabled="!!file">
          <option value="actividad">{{ t('kindActivity') }}</option>
          <option value="situacion">{{ t('kindSituation') }}</option>
        </select></label>
        <p v-if="file" class="hint full">{{ t('kindFixed') }}</p>
      </template>
      <label>{{ t('activityTitle') }}<input v-model="activity.title" maxlength="160" required /></label>
      <label v-if="!template && activity.kind === 'actividad'">{{ t('activityType') }}<select v-model="activity.activity_type">
        <option value="cuestionario">{{ t('quiz') }}</option><option value="juego">{{ t('game') }}</option>
        <option value="simulacion">{{ t('simulation') }}</option><option value="otra">{{ t('other') }}</option>
      </select></label>
      <label>{{ t('language') }}<select v-model="activity.language"><option value="es">{{ t('languageSpanish') }}</option><option value="ca">{{ t('languageCatalan') }}</option><option value="va">{{ t('languageValencian') }}</option><option value="en">{{ t('languageEnglish') }}</option></select></label>
      <label>{{ t('educationLevel') }}<select v-model="activity.level"><option v-for="item in LEVELS" :key="item.value" :value="item.value">{{ t(item.label) }}</option></select></label>
      <template v-if="activity.kind !== 'situacion'">
        <label>{{ t('course') }}<input v-model="activity.course" maxlength="80" :placeholder="t(courseExample(activity.level))" /></label>
        <label>{{ t('area') }}<input v-model="activity.area" maxlength="120" :placeholder="t('areaPlaceholder')" /></label>
        <p v-if="activity.level === 'idiomas'" class="hint full">{{ t('languageSchoolHint') }}</p>
      </template>
      <template v-if="activity.kind === 'situacion'">
        <label>{{ t('area') }}<input v-model="activity.area" maxlength="120" :placeholder="t('areaPlaceholder')" /></label>
        <label>{{ t('course') }}<input v-model="activity.course" maxlength="80" :placeholder="t(courseExample(activity.level))" /></label>
        <label>{{ t('sessions') }}<input v-model.number="activity.sessions" type="number" min="1" max="20" /></label>
        <label>{{ t('finalProduct') }}<input v-model="activity.final_product" maxlength="200" :placeholder="t('finalProductPlaceholder')" /></label>
        <label class="full">{{ t('challenge') }}<input v-model="activity.challenge" maxlength="300" /></label>
        <details class="full"><summary>{{ t('moreDetails') }}</summary>
          <label>{{ t('context') }}<textarea v-model="activity.context" maxlength="2000" rows="3" /></label>
          <label>{{ t('evaluationInstruments') }}<input v-model="activity.evaluation" maxlength="300" :placeholder="t('evaluationPlaceholder')" /></label>
          <label>{{ t('diversityNotes') }}<textarea v-model="activity.diversity" maxlength="2000" rows="2" /></label>
        </details>
      </template>
      <fieldset v-if="isCalc" class="full exercise-types">
        <legend>{{ t('calcOps') }}</legend>
        <label v-for="op in CALC_OPS" :key="op" class="check"><input v-model="activity.calc_ops" type="checkbox" :value="op" />{{ t(`calc_${op}`) }}</label>
        <label v-if="activity.calc_ops.includes('div')" class="check"><input v-model="activity.calc_remainder" type="checkbox" />{{ t('calcRemainder') }}</label>
        <label>{{ t('calcFormat') }}<select v-model="activity.calc_format">
          <option v-for="format in CALC_FORMATS" :key="format" :value="format">{{ t(`calcFormat_${format}`) }}</option></select></label>
        <label v-if="activity.calc_ops.includes('add') || activity.calc_ops.includes('sub')">{{ t('calcCarry') }}<select v-model="activity.calc_carry">
          <option v-for="carry in CALC_CARRIES" :key="carry" :value="carry">{{ t(`calcCarry_${carry}`) }}</option></select></label>
        <label>{{ t('calcDigits') }}<select v-model.number="activity.calc_digits">
          <option v-for="digits in [1, 2, 3, 4]" :key="digits" :value="digits">{{ digits }}</option></select></label>
        <label v-if="activity.calc_ops.includes('mul') && activity.calc_digits > 1">{{ t('calcMultiplier') }}<select v-model.number="activity.calc_multiplier">
          <option :value="1">{{ t('calcMultiplier_1') }}</option><option :value="2">{{ t('calcMultiplier_2') }}</option></select></label>
        <label>{{ t('calcCount') }}<input v-model.number="activity.calc_count" type="number" min="4" max="40" /></label>
        <label>{{ t('calcProblems') }}<input v-model.number="activity.calc_problems" type="number" min="0" max="8" /></label>
        <p class="hint">{{ t('calcHint') }}</p>
        <div class="actions"><button type="button" class="secondary" :disabled="dirty || calcBusy" @click="newOperations(true)">{{ t('calcNew') }}</button></div>
      </fieldset>
      <label v-if="activity.kind === 'ficha' && !isCalc" class="full check"><input v-model="activity.answer_key" type="checkbox" />
        <span>{{ t('answerKey') }}<span class="hint check-hint">{{ t('answerKeyHint') }}</span></span></label>
      <fieldset v-if="activity.kind === 'ficha' && !isCalc" class="full exercise-types">
        <legend>{{ t('exerciseTypes') }} <span v-if="!activity.reading" class="hint">({{ t('exerciseTypesHint') }})</span></legend>
        <label class="check"><input v-model="activity.reading" type="checkbox" />{{ t('readingOption') }}</label>
        <span v-if="activity.reading" class="hint">{{ t('readingHint') }}</span>
        <template v-else><label v-for="kind in EXERCISE_TYPES" :key="kind" class="check">
          <input v-model="activity.exercise_types" type="checkbox" :value="kind" />{{ t(`exercise_${kind}`) }}</label></template>
        <label>{{ t('exerciseCount') }}
          <input v-model.number="activity.exercise_count" type="number" :min="activity.reading ? 3 : 2" max="12" :placeholder="activity.reading ? '6' : t('exerciseCountAuto')" /></label>
        <label class="check"><input type="checkbox" :checked="activity.levels === 3"
          @change="activity.levels = ($event.target as HTMLInputElement).checked ? 3 : 1" />{{ t('multilevel') }}</label>
        <span class="hint">{{ t('multilevelHint') }}</span>
      </fieldset>
      <label class="full">{{ t('instructions') }}<textarea v-model="activity.instructions" :maxlength="MAX_INSTRUCTIONS" rows="6" /></label>
      <StartingMaterial class="full" v-if="!loading && !blocked && file" :project-id="projectId" @changed="generated = false" />
      <IllustratePanel class="full" v-if="!loading && !blocked && file && !generating" :project-id="projectId" :disabled="dirty"
        :brief="{ kind: activity.kind, template: typeof original.template === 'string' ? original.template : undefined, language: activity.language }"
        @placed="emit('generated'); if (documentKind) emit('openMaterials')" />
      <details class="full accessibility-options">
        <summary>{{ t('accessibility') }} <span class="hint">({{ t('optional') }})</span></summary>
        <label class="check"><input v-model="activity.accessibility.large_text" type="checkbox" />{{ t('largeText') }}</label>
        <label class="check"><input v-model="activity.accessibility.high_contrast" type="checkbox" />{{ t('highContrast') }}</label>
        <label>{{ t('printFont') }}
          <select v-model="activity.accessibility.font">
            <option v-for="font in PRINT_FONTS" :key="font" :value="font">{{ t(`printFont_${font}`) }}</option>
          </select>
          <span class="hint">{{ t('printFontHint') }}</span></label>
      </details>
      <div class="full actions"><button type="submit" :disabled="!dirty && !!file">{{ t('saveActivity') }}</button>
        <span v-if="dirty">{{ t('unsaved') }}</span><span v-else-if="file" role="status">{{ t('saved') }}</span></div>
    </form>
    <BriefImages v-if="!loading && !blocked && file" :project-id="projectId" :brief="activity" :disabled="generating"
      @changed="emit('resourceChanged')" />
    <div v-if="!dirty && file && !(isCalc && activity.calc_problems === 0)" class="actions first-version"><span class="badge">{{ t('nextStep') }}</span>
      <button type="button" :disabled="generating" @click="generateFirstVersion">
        {{ generating ? t('generatingFirstVersion') : generated ? t('regenerateFirstVersion')
          : activity.kind === 'situacion' ? t('generateSituation') : isCalc ? t('calcGenerateProblems') : activity.kind === 'ficha' ? t('generateWorksheet') : t('generateFirstVersion') }}</button>
      <span v-if="!generating" class="hint">{{ waitText(wait) }}</span>
    </div>
    <p v-if="needsProvider" class="notice">{{ t('needProviderFirst') }} <RouterLink to="/ai/providers">{{ t('myProviders') }}</RouterLink></p>
    <p v-if="!generated && !generating && !dirty && file" class="hint">{{ t('teacherNext') }}</p>
  </section>
</template>


<style scoped>
.accessibility-options { border: 1px solid var(--c-line); border-radius: var(--radius); padding: .4rem 1rem; margin: 1rem 0; background: var(--c-surface); }
.develop-sections { border: 1px solid var(--c-line); border-radius: var(--radius); padding: .4rem 1rem; margin: 1rem 0; background: var(--c-surface); }
.section-checks { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 0 1rem; }
</style>
