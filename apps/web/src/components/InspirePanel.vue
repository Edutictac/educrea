<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { locale, t } from '../i18n'
import { keepFocus } from '../services/keepFocus'
import { createVersion, filterItems, listInspire, noFilter, subjectName, valuesOf, type InspireItem } from '../services/inspire'
import { useAuthStore } from '../stores/auth'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ kinds: Record<string, { name: string; icon: string }> }>()
const auth = useAuthStore()
const router = useRouter()
const items = ref<InspireItem[]>([])
const bank = ref('')
const filter = ref(noFilter())
const loaded = ref(false)
const error = ref('')
const open = ref('')  // resource whose form is open
const changes = ref('')
const creating = ref(false)
const shown = computed(() => filterItems(items.value, filter.value))
const filtering = computed(() => Object.values(filter.value).some(value => value.trim()))
const kindName = (template: string) => props.kinds[template]?.name ?? template
const LANGUAGES = { es: 'languageSpanish', ca: 'languageCatalan', va: 'languageValencian', en: 'languageEnglish' } as const
const languageName = (code: string) => code in LANGUAGES ? t(LANGUAGES[code as keyof typeof LANGUAGES]) : code
const STAGES = { Infantil: 'earlyYears', Primaria: 'primary', Secundaria: 'secondary' } as const
const stageName = (stage: string) => stage in STAGES ? t(STAGES[stage as keyof typeof STAGES]) : stage
const selects = computed(() => [
  { id: 'stage' as const, label: t('educationLevel'), name: stageName },
  { id: 'subject' as const, label: t('area'), name: (value: string) => subjectName(value, locale.value) },
  { id: 'language' as const, label: t('language'), name: languageName },
  { id: 'template' as const, label: t('filterKind'), name: kindName },
].map(item => ({ ...item, values: valuesOf(items.value, item.id) })))

onMounted(load)
async function load() {
  error.value = ''
  try { const found = await listInspire(); items.value = found.items; bank.value = found.bank_url; loaded.value = true }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
}
async function clearFilter() {
  const restoreFocus = keepFocus()
  filter.value = noFilter()
  await restoreFocus('.inspire-filter input')
}
async function start(id: string) {
  open.value = id; changes.value = ''; error.value = ''
  await nextTick(); document.getElementById(`changes-${id}`)?.focus()
}
async function close(id: string) {
  open.value = ''
  await nextTick(); document.getElementById(`adapt-${id}`)?.focus()
}
async function create(id: string) {
  const restoreFocus = keepFocus()
  if (creating.value) return
  creating.value = true; error.value = ''
  try {
    const project = await createVersion(id, auth.csrf)
    const wanted = changes.value.trim()
    // The request is only written in the assistant: the teacher reviews it and decides whether to spend AI on it.
    await router.push({ path: `/projects/${project.id}`, state: wanted ? { adapt: `${t('inspireAsk')} ${wanted}` } : {} })
  } catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { creating.value = false; await restoreFocus() }
}
</script>

<template>
  <div>
    <p class="intro">{{ t('inspireIntro') }} <a v-if="bank" :href="`${bank}/?ui_lang=${locale}&format=educrea`" target="_blank" rel="noopener">{{ t('inspireOpenBank') }}</a></p>
    <p v-if="error" role="alert">{{ error }} <button v-if="!loaded" type="button" class="text-button" @click="load">{{ t('inspireRetry') }}</button></p>
    <p v-else-if="!loaded" role="status">{{ t('inspireLoading') }}</p>
    <template v-if="loaded">
      <form class="inspire-filter" role="search" :aria-label="t('inspireFilter')" @submit.prevent>
        <label class="wide">{{ t('filterSearch') }}<input v-model="filter.text" type="search" /></label>
        <template v-for="select in selects" :key="select.id">
          <label v-if="select.values.length > 1">{{ select.label }}<select v-model="filter[select.id]">
            <option value="">{{ t('filterAllKinds') }}</option>
            <option v-for="value in select.values" :key="value" :value="value">{{ select.name(value) }}</option></select></label>
        </template>
      </form>
      <p class="result" role="status">{{ shown.length }} {{ t('filterOf') }} {{ items.length }} {{ t('inspireCount') }}
        <button v-if="filtering" type="button" class="text-button" @click="clearFilter"><AppIcon name="x" :size="16" />{{ t('filterClear') }}</button></p>
      <p v-if="!shown.length" class="empty-state">{{ filtering ? t('inspireNothing') : t('inspireEmpty') }}</p>
      <ul class="inspire-list">
        <li v-for="item in shown" :key="item.id" class="card">
          <img v-if="item.thumbnail" :src="`/api/inspire/${item.id}/thumbnail`" alt="" loading="lazy" width="320" height="180" />
          <h2>{{ item.title }}</h2>
          <p class="meta">{{ [kindName(item.template), stageName(item.stage), subjectName(item.subject, locale), languageName(item.language)].filter(Boolean).join(' · ') }}</p>
          <p v-if="item.description" class="description">{{ item.description }}</p>
          <p class="meta">{{ [item.author, item.license].filter(Boolean).join(' · ') }}</p>
          <form v-if="open === item.id" @submit.prevent="create(item.id)" @keydown.esc="close(item.id)">
            <label>{{ t('inspireChanges') }}<textarea :id="`changes-${item.id}`" v-model="changes" rows="3" maxlength="1000"
              :placeholder="t('inspireChangesExample')" :aria-describedby="`hint-${item.id}`" /></label>
            <p :id="`hint-${item.id}`" class="hint">{{ t('inspireChangesHint') }}</p>
            <div class="actions"><button type="submit" :disabled="creating">{{ creating ? t('creating') : t('inspireCreate') }}</button>
              <button type="button" class="secondary" :disabled="creating" @click="close(item.id)">{{ t('cancel') }}</button></div>
          </form>
          <div v-else class="actions">
            <button v-if="item.adaptable" :id="`adapt-${item.id}`" type="button" :disabled="creating" @click="start(item.id)">
              {{ t('inspireAdapt') }}<span class="sr-only">: {{ item.title }}</span></button>
            <a class="button secondary" :href="item.url" target="_blank" rel="noopener"><AppIcon name="eye" :size="18" />{{ t('inspireView') }}<span class="sr-only">: {{ item.title }}</span></a>
          </div>
          <p v-if="!item.adaptable" class="hint">{{ t('inspireOnlyView') }}</p>
        </li>
      </ul>
    </template>
  </div>
</template>

<style scoped>
.inspire-filter { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: .8rem; align-items: end; }
.inspire-filter label { margin: 0; font-size: .88rem; }
.inspire-filter .wide { grid-column: span 2; }
.result { display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .8rem; min-height: 42px; margin: .8rem 0 0; color: var(--c-muted); }
.inspire-list { list-style: none; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(270px, 1fr)); gap: 1rem; }
.inspire-list .card { margin: 0; display: flex; flex-direction: column; overflow: hidden; }
.inspire-list img { width: 100%; height: auto; aspect-ratio: 16 / 9; object-fit: cover; object-position: top; border-radius: 8px; border: 1px solid var(--c-line); background: #fff; }
.inspire-list h2 { font-size: 1.08rem; margin: .8rem 0 0; overflow-wrap: anywhere; }
.inspire-list p { margin: .3rem 0 0; font-size: .92rem; }
.inspire-list .meta { color: var(--c-muted); font-size: .84rem; }
.description { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 4; line-clamp: 4; overflow: hidden; }
.inspire-list .actions { margin-top: auto; padding-top: .9rem; }
</style>
