<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { t } from '../i18n'
import { keepFocus } from '../services/keepFocus'
import { assetUrl, listAssets, updateAsset, type Asset } from '../services/assets'
import { IMAGE_BANKS, bankName, bankNoticeKey, importBankItem, searchImageBank, type BankItem, type BankProvider } from '../services/imageBanks'
import { briefQueries, importedBankKeys, suggestImages } from '../services/imageSuggestions'
import { useAuthStore } from '../stores/auth'

interface Brief {
  title?: string
  area?: string
  challenge?: string
  final_product?: string
  instructions?: string
  context?: string
  language?: string
}

const props = defineProps<{ projectId: string; brief: Brief; disabled?: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const auth = useAuthStore()

type Language = 'es' | 'ca' | 'va' | 'en'
const langOf = (value?: string): Language => value === 'ca' || value === 'va' || value === 'en' ? value : 'es'

const assets = ref<Asset[]>([])
const loaded = ref(false)
const loadingAssets = ref(false)
const assetsError = ref('')
const queries = ref<string[]>([])
const suggestions = ref<BankItem[]>([])
const suggesting = ref(false)
const suggestError = ref('')
const query = ref('')
const provider = ref<BankProvider>('arasaac')
const language = ref<Language>(langOf(props.brief.language))
const manual = ref<BankItem[]>([])
const manualBusy = ref(false)
const manualError = ref('')
const importing = ref<number | string | null>(null)
const status = ref('')
const error = ref('')
const saving = ref('')
const imported = computed(() => importedBankKeys(assets.value))
const isImported = (item: BankItem) => imported.value.has(`${item.provider}:${item.id}`)
let request: AbortController | null = null

watch(() => props.brief.language, value => { language.value = langOf(value) })

async function loadAssets() {
  loadingAssets.value = true; assetsError.value = ''
  try { assets.value = await listAssets(props.projectId) }
  catch (cause) { assetsError.value = cause instanceof Error ? cause.message : t('error') }
  finally { loadingAssets.value = false; loaded.value = true }
}
function onToggle(event: Event) {
  if ((event.target as HTMLDetailsElement).open && !loaded.value) void loadAssets()
}
async function suggest() {
  const restoreFocus = keepFocus()
  const terms = briefQueries(props.brief)
  suggestError.value = ''; status.value = ''
  if (!terms.length) { suggestError.value = t('briefImagesNoQueries'); return }
  request?.abort(); request = new AbortController()
  suggesting.value = true
  try {
    const result = await suggestImages(terms, language.value, imported.value, provider.value, request.signal)
    queries.value = result.queries
    suggestions.value = result.items
    if (result.failed.length) suggestError.value = `${t('briefImagesPartial')}: ${result.failed.join(', ')}`
  } catch (cause) {
    if ((cause as Error)?.name !== 'AbortError') suggestError.value = cause instanceof Error ? cause.message : t('error')
  } finally { suggesting.value = false; await restoreFocus() }
}
async function search() {
  const restoreFocus = keepFocus()
  const term = query.value.trim()
  manualError.value = ''; status.value = ''
  if (!term) { manualError.value = t('imageBankNoQuery'); return }
  manualBusy.value = true
  try { manual.value = (await searchImageBank(provider.value, term, language.value)).items }
  catch (cause) { manualError.value = cause instanceof Error ? cause.message : t('error') }
  finally { manualBusy.value = false; await restoreFocus() }
}
async function add(item: BankItem) {
  const restoreFocus = keepFocus()
  error.value = ''; status.value = ''; importing.value = item.id
  try {
    const asset = await importBankItem(props.projectId, item, item.title, auth.csrf)
    assets.value = [...assets.value, asset].sort((a, b) => a.path.localeCompare(b.path))
    status.value = `${t('imageBankAdded')}: ${asset.path}`
    emit('changed')
  } catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { importing.value = null; await restoreFocus('.brief-images > summary') }
}
async function saveAlt(asset: Asset) {
  const restoreFocus = keepFocus()
  const value = asset.alt.trim()
  if (!value) { error.value = t('imageAltRequired'); return }
  error.value = ''; saving.value = asset.id
  try {
    const updated = await updateAsset(props.projectId, asset.id, value, asset.credit, auth.csrf)
    assets.value = assets.value.map(item => item.id === updated.id ? updated : item)
    status.value = t('briefImagesAltSaved')
    emit('changed')
  } catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { saving.value = ''; await restoreFocus() }
}
onMounted(loadAssets)
</script>

<template>
  <details class="brief-images" @toggle="onToggle">
    <summary><AppIcon name="image" :size="16" /> {{ t('briefImagesTitle') }}
      <span class="hint">({{ t('optional') }})</span>
      <span v-if="assets.length" class="badge">{{ t('briefImagesCount').replace('{n}', String(assets.length)) }}</span>
    </summary>
    <p class="hint">{{ t('briefImagesIntro') }}</p>
    <div class="actions">
      <label class="brief-provider">{{ t('imageBankProvider') }}
        <select v-model="provider" @change="suggestions = []; manual = []; queries = []">
          <option v-for="bank in IMAGE_BANKS" :key="bank.id" :value="bank.id">{{ bank.name }}</option>
        </select>
      </label>
      <button type="button" :disabled="suggesting || disabled" @click="suggest">
        {{ suggesting ? t('briefImagesSuggesting') : t('briefImagesSuggest') }}</button>
      <span v-if="queries.length" class="hint">{{ t('briefImagesTerms') }}: {{ queries.join(' · ') }}</span>
    </div>
    <p v-if="bankNoticeKey(provider) && (provider !== 'openverse' || suggesting || manualBusy)" class="hint" role="status">{{ t(bankNoticeKey(provider)!) }}</p>
    <p v-if="suggestError" role="alert">{{ suggestError }}</p>
    <p role="status">{{ status }}</p>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-if="!suggesting && !suggestions.length && !suggestError" class="hint">{{ t('briefImagesHint') }}</p>
    <ul v-if="suggestions.length" class="brief-grid">
      <li v-for="item in suggestions" :key="item.id">
        <img :src="item.thumbnail_url" :alt="item.title" loading="lazy" width="72" height="72" />
        <div>
          <strong>{{ item.title }}</strong>
          <p class="hint">{{ item.keywords.join(' · ') }}</p>
          <p class="hint">{{ item.license }} · <a :href="item.source_url" target="_blank" rel="noopener noreferrer">{{ bankName(item.provider) }}</a></p>
          <button type="button" class="secondary" :disabled="importing !== null || disabled" :aria-disabled="isImported(item)" @click="isImported(item) || add(item)">
            {{ isImported(item) ? t('imageBankAddedShort') : t('imageBankAdd') }}<span class="sr-only">: {{ item.title }}</span></button>
        </div>
      </li>
    </ul>
    <details class="brief-search">
      <summary>{{ t('briefImagesSearchManual') }}</summary>
      <form class="brief-form" @submit.prevent="search">
        <label>{{ t('imageBankSearch') }}<input v-model="query" maxlength="80" :placeholder="t('imageBankSearchPlaceholder')" /></label>
        <label>{{ t('imageBankLanguage') }}<select v-model="language">
          <option value="es">{{ t('languageSpanish') }}</option>
          <option value="ca">{{ t('languageCatalan') }}</option>
          <option value="va">{{ t('languageValencian') }}</option>
          <option value="en">{{ t('languageEnglish') }}</option>
        </select></label>
        <button type="submit" :disabled="manualBusy || disabled">{{ t('imageBankSearchButton') }}</button>
      </form>
      <p v-if="manualError" role="alert">{{ manualError }}</p>
      <p v-if="!manualBusy && !manual.length && !manualError" class="hint">{{ t('briefImagesManualHint') }}</p>
      <ul v-if="manual.length" class="brief-grid">
        <li v-for="item in manual" :key="item.id">
          <img :src="item.thumbnail_url" :alt="item.title" loading="lazy" width="72" height="72" />
          <div>
            <strong>{{ item.title }}</strong>
            <p class="hint">{{ item.license }}</p>
            <button type="button" class="secondary" :disabled="importing !== null || disabled" :aria-disabled="isImported(item)" @click="isImported(item) || add(item)">
              {{ isImported(item) ? t('imageBankAddedShort') : t('imageBankAdd') }}<span class="sr-only">: {{ item.title }}</span></button>
          </div>
        </li>
      </ul>
    </details>
    <p class="hint">{{ t('imageBankLicense') }}<span v-if="provider === 'arasaac'"> · {{ t('imageBankNoCommercial') }}</span></p>
    <section class="brief-project">
      <h3>{{ t('briefImagesProject') }}</h3>
      <p v-if="loadingAssets" class="hint">{{ t('loading') }}</p>
      <p v-else-if="assetsError" role="alert">{{ assetsError }}</p>
      <p v-else-if="!assets.length" class="hint">{{ t('briefImagesNone') }}</p>
      <ul v-else class="brief-project-list">
        <li v-for="asset in assets" :key="asset.id">
          <img :src="assetUrl(projectId, asset)" :alt="asset.alt" loading="lazy" width="64" />
          <strong :title="asset.path">{{ asset.path }}</strong>
          <label class="sr-only" :for="`alt-${asset.id}`">{{ t('imageAlt') }}: {{ asset.path }}</label>
          <input :id="`alt-${asset.id}`" v-model="asset.alt" maxlength="300" />
          <button type="button" class="secondary" :disabled="saving === asset.id" @click="saveAlt(asset)">{{ t('save') }}<span class="sr-only">: {{ asset.path }}</span></button>
        </li>
      </ul>
    </section>
    <p class="hint">{{ t('briefImagesAiHint') }}</p>
  </details>
</template>

<style scoped>
.brief-images { border: 1px solid var(--c-line); border-radius: var(--radius); padding: .4rem 1rem; margin: 1rem 0; background: var(--c-surface); }
.brief-grid { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(15rem, 1fr)); gap: .8rem; }
.brief-grid li { display: flex; gap: .7rem; align-items: flex-start; border: 1px solid var(--c-line); border-radius: 6px; padding: .6rem; }
.brief-grid img { width: 72px; height: 72px; flex: 0 0 auto; object-fit: contain; background: #fff; border: 1px solid #ddd; border-radius: 4px; }
.brief-grid p { margin: .15rem 0; }
.brief-search { margin: 1rem 0; }
.brief-form { display: flex; flex-wrap: wrap; gap: .5rem; align-items: end; margin: .6rem 0; }
.brief-form input { flex: 1 1 14rem; }
.brief-provider { display: flex; align-items: center; gap: .4rem; }
.brief-project h3 { margin-bottom: .4rem; }
.brief-project-list { list-style: none; padding: .2rem 0 .4rem; display: flex; gap: .7rem; overflow-x: auto; }
.brief-project-list li { flex: 0 0 9rem; display: grid; gap: .3rem; align-items: start; }
.brief-project-list img { width: 64px; height: 64px; object-fit: contain; background: #fff; border: 1px solid #ddd; border-radius: 4px; }
.brief-project-list strong { font-size: .8rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.brief-project-list input { width: 100%; }
</style>
