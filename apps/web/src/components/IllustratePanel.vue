<script setup lang="ts">
// «Ilustrar este recurso»: the text AI reads the content and proposes ideas. Each idea comes with ARASAAC pictograms,
// which can be combined into a strip, and any other free bank can be searched. Generating an image with AI is the
// last option and warns about the quota first. The chosen images are placed by one proposal, with history and undo.
import { computed, onMounted, ref } from 'vue'
import { locale, t } from '../i18n'
import { keepFocus } from '../services/keepFocus'
import { choiceBody } from '../services/aiChoice'
import { includedStatus, type IncludedStatus } from '../services/ai'
import type { GeneratedImage } from '../services/images'
import { MAX_ILLUSTRATIONS, generateForIdea, illustrationPrompts, illustrationTarget, pictogramsForIdeas, placeIllustrations,
  saveGenerated, savePicked, togglePick, type IllustrationStyle } from '../services/illustrations'
import { SOURCES, searchSource, type HubItem, type SearchLanguage, type SourceId } from '../services/rebostHub'
import { useAuthStore } from '../stores/auth'
import { useFilesStore } from '../stores/files'

interface Idea { alt: string; prompt: string; word: string; source: SourceId; options: HubItem[]; picked: HubItem[]
  arrows: boolean; searched: boolean; generated: GeneratedImage | null; saved: string; error: string }

const props = defineProps<{ projectId: string; brief: { kind?: string; template?: string; language?: string }; disabled?: boolean }>()
const emit = defineEmits<{ placed: [] }>()
const auth = useAuthStore()
const files = useFilesStore()
const count = ref(3)
const style: IllustrationStyle = 'plana' // only shapes the suggested description, which the teacher can edit
const ideas = ref<Idea[]>([])
const quota = ref<IncludedStatus | null>(null)
const rightsOk = ref(false)
const busy = ref(false)
const progress = ref('')
const error = ref('')
const success = ref('')
const placing = ref(false)
let controller: AbortController | null = null

const language = computed<SearchLanguage>(() => {
  const value = props.brief.language ?? locale.value
  return value === 'es' || value === 'en' ? value : 'va'
})
const target = computed(() => illustrationTarget(props.brief))
const hasContent = computed(() => !!target.value && files.items.some(item => item.path === target.value))
const images = computed(() => quota.value?.images ?? null)
const credits = computed(() => images.value?.credits_per_image ?? 0)
const imagesLeft = computed(() => images.value ? images.value.available_remaining ?? images.value.remaining : 0)
const percent = computed(() => Math.round(100 * credits.value / (quota.value?.credits_limit || 100)))
const fill = (text: string) => text.replace('{credits}', String(credits.value)).replace('{percent}', String(percent.value))
  .replace('{n}', String(imagesLeft.value))
const isChosen = (idea: Idea) => !!idea.generated || idea.picked.length > 0
const canPlace = computed(() => !busy.value && !props.disabled && ideas.value.some(isChosen)
  && ideas.value.every(idea => !isChosen(idea) || idea.alt.trim()))
const message = (cause: unknown) => cause instanceof Error ? cause.message : t('error')

async function refresh() { quota.value = await includedStatus().catch(() => null) }
onMounted(refresh)

async function propose() {
  const restoreFocus = keepFocus()
  busy.value = true; error.value = ''; success.value = ''; progress.value = t('illustrationsWriting')
  try {
    const prompts = await illustrationPrompts(props.projectId, count.value, style, auth.csrf, true)
    progress.value = t('illustrateSearching')
    const found = await pictogramsForIdeas(prompts.map(item => item.terms ?? []), language.value)
    ideas.value = prompts.map((item, index) => ({ alt: item.alt, prompt: item.prompt, word: '', source: 'arasaac' as SourceId,
      ...found[index], arrows: false, searched: true, generated: null, saved: '', error: '' }))
  } catch (cause) { error.value = message(cause) }
  finally { busy.value = false; progress.value = ''; await refresh(); await restoreFocus() }
}

async function search(idea: Idea) {
  const restoreFocus = keepFocus()
  if (!idea.word.trim()) return
  busy.value = true; idea.error = ''
  try {
    const found = await searchSource(idea.source, idea.word.trim(), language.value)
    // What is already picked stays visible, so a strip can mix words from several searches.
    idea.options = [...idea.picked, ...found.filter(item => !idea.picked.some(known => known.key === item.key))].slice(0, 16)
    idea.searched = true
  } catch (cause) { idea.error = message(cause) } finally { busy.value = false; await restoreFocus() }
}

function toggle(idea: Idea, item: HubItem) { idea.picked = togglePick(idea.picked, item); idea.generated = null; idea.saved = '' }
function clear(idea: Idea) { idea.picked = []; idea.generated = null; idea.saved = '' }

async function generate(idea: Idea) {
  const restoreFocus = keepFocus()
  if (!images.value || !rightsOk.value) return
  busy.value = true; idea.error = ''; progress.value = t('illustrateGenerating')
  try {
    idea.generated = await generateForIdea(props.projectId, idea.prompt, images.value.model, auth.csrf)
    idea.picked = []; idea.saved = ''
  } catch (cause) { idea.error = message(cause) }
  finally { busy.value = false; progress.value = ''; await refresh(); await restoreFocus() }
}

async function place() {
  const restoreFocus = keepFocus()
  busy.value = true; error.value = ''; success.value = ''; progress.value = t('illustrationsPlacing')
  try {
    for (const [index, idea] of ideas.value.entries()) {
      if (!isChosen(idea) || idea.saved) continue
      // Kept in `saved`: retrying after a failure must not import nor upload it again.
      idea.saved = idea.generated
        ? await saveGenerated(props.projectId, idea.generated, idea.alt.trim(), index + 1, auth.csrf)
        : await savePicked(props.projectId, idea.picked, idea.alt.trim(), idea.arrows, auth.csrf)
    }
    const paths = [...new Set(ideas.value.filter(isChosen).map(idea => idea.saved))]
    controller = new AbortController(); placing.value = true
    const proposal = await placeIllustrations(props.projectId, paths, choiceBody(), auth.csrf, controller.signal, () => undefined)
    if (proposal.status === 'applied') { success.value = t('illustrationsPlaced'); ideas.value = []; rightsOk.value = false; emit('placed') }
    else error.value = `${t('illustrationsPlaceFailed')} ${t('proposalNeedsReview')}`
  } catch (cause) { error.value = `${t('illustrationsPlaceFailed')} ${message(cause)}` }
  finally {
    busy.value = false; placing.value = false; progress.value = ''; controller = null
    await files.load(props.projectId).catch(() => undefined)
    await refresh()
    await restoreFocus('.illustrate > summary')
  }
}
</script>

<template>
  <details v-if="target" class="illustrate">
    <summary>{{ t('illustrateTitle') }} <span class="hint">({{ t('optional') }})</span></summary>
    <p class="hint">{{ t('illustrateHint') }}</p>
    <p v-if="!hasContent" class="notice">{{ t('illustrateNeedsContent') }}</p>
    <template v-else>
      <div class="row">
        <label>{{ t('illustrationsCount') }}<select v-model.number="count" :disabled="busy">
          <option v-for="n in MAX_ILLUSTRATIONS" :key="n" :value="n">{{ n }}</option></select></label>
        <button type="button" :class="{ secondary: ideas.length }" :disabled="busy || disabled" @click="propose">{{ t('illustrateIdeas') }}</button>
      </div>
      <p class="hint">{{ t('illustrateIdeasCost') }}</p>
      <p v-if="ideas.length" class="hint">{{ t('illustrateCombine') }}</p>
      <fieldset v-for="(idea, index) in ideas" :key="index" class="idea" :disabled="busy">
        <legend>{{ t('illustrateIdea') }} {{ index + 1 }}</legend>
        <label>{{ t('imageAlt') }}<input v-model="idea.alt" maxlength="300" /></label>
        <ul v-if="idea.options.length" class="options" :aria-label="t('illustratePictograms')">
          <li v-for="item in idea.options" :key="item.key">
            <button type="button" class="option" :aria-pressed="idea.picked.some(known => known.key === item.key)" @click="toggle(idea, item)">
              <img v-if="item.thumb" :src="item.thumb" alt="" width="72" height="72" loading="lazy" />
              <span>{{ item.title }}</span></button>
          </li>
        </ul>
        <p v-else-if="idea.searched" class="hint">{{ t('illustrateNothing') }}</p>
        <div class="chosen" aria-live="polite">
          <template v-if="idea.generated"><strong>{{ t('illustrateGenerated') }}</strong>
            <img :src="`data:${idea.generated.media_type};base64,${idea.generated.image_base64}`" :alt="idea.alt" width="180" /></template>
          <template v-else-if="idea.picked.length"><strong>{{ t('illustrateChosen') }}: </strong>
            <template v-for="(item, position) in idea.picked" :key="item.key">
              <span v-if="position" aria-hidden="true">{{ idea.arrows ? '→' : '+' }}</span>
              <img v-if="item.thumb" :src="item.thumb" :alt="item.title" width="72" height="72" /><span v-else>{{ item.title }}</span></template>
            <span class="hint">{{ idea.picked[0].sourceName }} · {{ idea.picked[0].license }}</span></template>
          <span v-else class="hint">{{ t('illustrateSkip') }}</span>
          <button v-if="isChosen(idea)" type="button" class="ghost" @click="clear(idea)">{{ t('illustrateRemove') }}</button>
        </div>
        <label v-if="idea.picked.length > 1" class="check"><input v-model="idea.arrows" type="checkbox" @change="idea.saved = ''" />{{ t('illustrateArrows') }}</label>
        <details><summary>{{ t('illustrateMore') }}</summary>
          <div class="row">
            <label>{{ t('illustrateSource') }}<select v-model="idea.source"><option v-for="s in SOURCES" :key="s.id" :value="s.id">{{ s.name }}</option></select></label>
            <label>{{ t('illustrateWord') }}<input v-model="idea.word" maxlength="80" @keydown.enter.prevent="search(idea)" /></label>
            <button type="button" class="secondary" @click="search(idea)">{{ t('imageBankSearchButton') }}</button>
          </div></details>
        <details v-if="images"><summary>{{ t('illustrateGenerateTitle') }}</summary>
          <p v-if="imagesLeft < 1" class="notice">{{ t('illustrateGenerateNone') }}</p>
          <template v-else>
            <p class="notice">{{ fill(t('illustrateGenerateWarn')) }}</p>
            <label>{{ t('imagePrompt') }}<textarea v-model="idea.prompt" rows="3" maxlength="1000" /></label>
            <label class="check"><input v-model="rightsOk" type="checkbox" />{{ t('imageRightsNoPersonal') }}</label>
            <button type="button" class="secondary" :disabled="!rightsOk || idea.prompt.trim().length < 3" @click="generate(idea)">{{ fill(t('illustrateGenerate')) }}</button>
          </template></details>
        <p v-if="idea.error" role="alert">{{ idea.error }}</p>
      </fieldset>
      <div v-if="ideas.length" class="actions"><button type="button" :disabled="!canPlace" @click="place">{{ t('illustratePlace') }}</button>
        <button v-if="placing" type="button" class="secondary" @click="controller?.abort()">{{ t('cancel') }}</button></div>
      <p v-if="progress" role="status">{{ progress }}</p>
    </template>
    <p v-if="success" class="notice ok" role="status">{{ success }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
  </details>
</template>

<style scoped>
.illustrate { border: 1px solid var(--c-line); border-radius: var(--radius); padding: .4rem 1rem; margin: 1rem 0; background: var(--c-surface); }
.row { display: flex; gap: 1rem; flex-wrap: wrap; align-items: end; }
.idea { border: 1px solid var(--c-line); border-radius: var(--radius); margin: 1rem 0; padding: .6rem 1rem; min-width: 0; }
.options { display: flex; flex-wrap: wrap; gap: .5rem; list-style: none; padding: 0; margin: .6rem 0; }
.option { display: grid; justify-items: center; gap: .2rem; width: 104px; min-height: 104px; padding: .4rem; background: #fff; color: #1f2937; border: 2px solid var(--c-line); font-weight: 400; overflow-wrap: anywhere; }
.option[aria-pressed='true'] { border-color: #1d4ed8; box-shadow: 0 0 0 2px #1d4ed8; font-weight: 700; }
.chosen { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; margin: .5rem 0; }
.chosen img { background: #fff; border-radius: 6px; height: auto; }
</style>
