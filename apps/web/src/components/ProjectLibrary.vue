<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import { useRouter } from 'vue-router'
import { locale, t } from '../i18n'
import { keepFocus } from '../services/keepFocus'
import { allTags, emptyFilter, filterProjects, FREE_KIND, isFiltering, kindOf, MAX_TAG_CHARS, MAX_TAGS, parseTags, sameTag } from '../services/projectFilter'
import { useProjectsStore, type Project } from '../stores/projects'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ kinds: Record<string, { name: string; icon: string }> }>()
const projects = useProjectsStore()
const router = useRouter()
const error = ref('')
const deleting = ref<string | null>(null)

const filter = computed(() => projects.filter)
const shown = computed(() => filterProjects(projects.items, projects.filter, locale.value))
const filtering = computed(() => isFiltering(projects.filter))
const tags = computed(() => allTags(projects.items))
const kindName = (kind: string) => props.kinds[kind]?.name ?? props.kinds[FREE_KIND]?.name ?? kind
const usedKinds = computed(() => [...new Set(projects.items.map(kindOf))]
  .map(id => ({ id, name: kindName(id) })).sort((a, b) => a.name.localeCompare(b.name)))
const isActive = (tag: string) => filter.value.tags.some(active => sameTag(active, tag))
function toggleTag(tag: string) {
  projects.filter.tags = isActive(tag) ? filter.value.tags.filter(active => !sameTag(active, tag)) : [...filter.value.tags, tag]
}
async function clearFilters() {
  const restoreFocus = keepFocus()
  projects.filter = { ...emptyFilter(), sort: filter.value.sort, dateField: filter.value.dateField }
  await restoreFocus('.library-filter input')
}

const day = computed(() => new Intl.DateTimeFormat(locale.value === 'va' ? 'ca' : locale.value, { day: 'numeric', month: 'short', year: 'numeric' }))
const when = (value: string) => day.value.format(new Date(value))

const editing = ref<string | null>(null)
const draft = ref({ title: '', tags: '' })
const saving = ref(false)
const draftTags = computed(() => parseTags(draft.value.tags, tags.value.map(tag => tag.name)))
const tagProblem = computed(() => draftTags.value.length > MAX_TAGS || draftTags.value.some(tag => tag.length > MAX_TAG_CHARS))
const suggestions = computed(() => tags.value.filter(tag => !draftTags.value.some(own => sameTag(own, tag.name))).slice(0, 8))
async function edit(project: Project) {
  error.value = ''; editing.value = project.id
  draft.value = { title: project.title, tags: project.tags.join(', ') }
  await nextTick(); document.getElementById(`name-${project.id}`)?.focus()
}
async function closeEdit(id: string) {
  editing.value = null
  await nextTick(); document.getElementById(`edit-${id}`)?.focus()
}
function suggest(tag: string) { draft.value.tags = [...draftTags.value, tag].join(', ') }
async function save(project: Project) {
  if (saving.value || tagProblem.value || !draft.value.title.trim()) return
  error.value = ''; saving.value = true
  try {
    const title = draft.value.title.trim()
    await projects.update(project.id, { tags: draftTags.value, ...(title !== project.title ? { title } : {}) })
    await closeEdit(project.id)
  } catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { saving.value = false }
}
async function duplicate(id: string) {
  error.value = ''
  try { const copy = await projects.duplicate(id); await router.push(`/projects/${copy.id}`) }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
}
async function removeProject(id: string, name: string) {
  const restoreFocus = keepFocus()
  // Irreversible: files, history, images, videos and sources go with it.
  if (!confirm(`${t('confirmDeleteProject')}\n\n«${name}»`)) return
  error.value = ''; deleting.value = id
  const place = Math.max(1, Math.min(shown.value.findIndex(project => project.id === id) + 1, shown.value.length - 1))
  try { await projects.remove(id) }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { deleting.value = null; await restoreFocus(`.project-list li:nth-child(${place}) a`, '#tab-new') }
}
</script>

<template>
  <div>
    <p v-if="error" role="alert">{{ error }}</p>
    <form class="library-filter" role="search" :aria-label="t('filterProjects')" @submit.prevent>
      <label class="wide">{{ t('filterSearch') }}<input v-model="filter.text" type="search" :placeholder="t('filterSearchHint')" /></label>
      <label>{{ t('filterKind') }}<select v-model="filter.kind"><option value="">{{ t('filterAllKinds') }}</option>
        <option v-for="kind in usedKinds" :key="kind.id" :value="kind.id">{{ kind.name }}</option></select></label>
      <label>{{ t('filterDate') }}<select v-model="filter.range">
        <option value="">{{ t('filterAnyDate') }}</option><option value="today">{{ t('filterToday') }}</option>
        <option value="week">{{ t('filterWeek') }}</option><option value="month">{{ t('filterMonth') }}</option>
        <option value="course">{{ t('filterCourse') }}</option><option value="custom">{{ t('filterCustom') }}</option></select></label>
      <label v-if="filter.range">{{ t('filterDateField') }}<select v-model="filter.dateField">
        <option value="updated">{{ t('filterUpdated') }}</option><option value="created">{{ t('filterCreated') }}</option></select></label>
      <template v-if="filter.range === 'custom'">
        <label>{{ t('filterFrom') }}<input v-model="filter.from" type="date" :max="filter.to || undefined" /></label>
        <label>{{ t('filterTo') }}<input v-model="filter.to" type="date" :min="filter.from || undefined" /></label>
      </template>
      <label>{{ t('sortBy') }}<select v-model="filter.sort">
        <option value="updated">{{ t('sortUpdated') }}</option><option value="created">{{ t('sortCreated') }}</option>
        <option value="oldest">{{ t('sortOldest') }}</option><option value="title">{{ t('sortTitle') }}</option></select></label>
    </form>
    <div v-if="tags.length" class="tag-row" role="group" :aria-label="t('tags')">
      <span>{{ t('tags') }}:</span>
      <button v-for="tag in tags" :key="tag.name" type="button" class="tag" :aria-pressed="isActive(tag.name)" @click="toggleTag(tag.name)">
        {{ tag.name }} <small>{{ tag.count }}</small></button>
    </div>
    <p v-else class="hint">{{ t('tagsIntro') }}</p>
    <p class="result" role="status">{{ shown.length }} {{ t('filterOf') }} {{ projects.items.length }} {{ t('filterProjectsCount') }}
      <button v-if="filtering" type="button" class="text-button" @click="clearFilters"><AppIcon name="x" :size="16" />{{ t('filterClear') }}</button></p>

    <p v-if="!shown.length" class="empty-state">{{ t('filterNothing') }}</p>
    <ul class="project-list"><li v-for="project in shown" :key="project.id" class="card" :class="{ editing: editing === project.id }">
      <form v-if="editing === project.id" @submit.prevent="save(project)" @keydown.esc="closeEdit(project.id)">
        <label>{{ t('projectTitle') }}<input :id="`name-${project.id}`" v-model="draft.title" required maxlength="160" /></label>
        <label>{{ t('tags') }}<input v-model="draft.tags" :placeholder="t('tagsPlaceholder')" :aria-invalid="tagProblem" :aria-describedby="`tags-${project.id}`" /></label>
        <p :id="`tags-${project.id}`" class="hint" :class="{ problem: tagProblem }">{{ t('tagsHint') }}</p>
        <div v-if="suggestions.length" class="tag-row"><button v-for="tag in suggestions" :key="tag.name" type="button" class="tag" @click="suggest(tag.name)">
          <AppIcon name="plus" :size="13" />{{ tag.name }}</button></div>
        <div class="actions"><button type="submit" :disabled="saving || tagProblem || !draft.title.trim()">{{ t('save') }}</button>
          <button type="button" class="secondary" :disabled="saving" @click="closeEdit(project.id)">{{ t('cancel') }}</button></div>
      </form>
      <template v-else>
        <span class="project-icon"><AppIcon :name="kinds[kindOf(project)]?.icon ?? 'folder'" :size="20" /></span>
        <RouterLink :to="`/projects/${project.id}`">{{ project.title }}</RouterLink>
        <p class="meta">{{ kindName(kindOf(project)) }}</p>
        <p v-if="project.description">{{ project.description }}</p>
        <p class="meta">{{ t('projectUpdated') }} <time :datetime="project.updated_at">{{ when(project.updated_at) }}</time> ·
          {{ t('projectCreated') }} <time :datetime="project.created_at">{{ when(project.created_at) }}</time></p>
        <div v-if="project.tags.length" class="tag-row on-card"><button v-for="tag in project.tags" :key="tag" type="button" class="tag"
          :aria-pressed="isActive(tag)" :title="t('filterByTag')" @click="toggleTag(tag)">{{ tag }}</button></div>
        <div class="card-action">
          <button :id="`edit-${project.id}`" type="button" class="ghost icon-only" :title="t('editProject')" @click="edit(project)">
            <AppIcon name="pencil" :size="18" /><span class="sr-only">{{ t('editProject') }}: {{ project.title }}</span></button>
          <button type="button" class="ghost icon-only" :title="t('duplicateProject')" @click="duplicate(project.id)">
            <AppIcon name="copy" :size="18" /><span class="sr-only">{{ t('duplicateProject') }}: {{ project.title }}</span></button>
          <button type="button" class="ghost icon-only" :title="t('deleteProject')" :disabled="deleting === project.id"
            @click="removeProject(project.id, project.title)">
            <AppIcon name="trash-2" :size="18" /><span class="sr-only">{{ t('deleteProject') }}: {{ project.title }}</span></button>
        </div>
      </template>
    </li></ul>
  </div>
</template>

<style scoped>
.library-filter { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: .8rem; align-items: end; }
.library-filter label { margin: 0; font-size: .88rem; }
.library-filter .wide { grid-column: span 2; }
.tag-row { display: flex; flex-wrap: wrap; align-items: center; gap: .4rem; margin: .9rem 0 0; font-size: .88rem; color: var(--c-muted); }
.tag { min-height: 30px; padding: .2rem .7rem; border-radius: 999px; font-size: .84rem; gap: .3rem; background: var(--c-surface); color: var(--c-brand-700); border-color: var(--c-line-2); }
.tag:hover:not(:disabled) { background: var(--c-brand-50); border-color: var(--c-brand); }
.tag[aria-pressed=true], .tag[aria-pressed=true]:hover:not(:disabled) { background: var(--c-brand); color: #fff; border-color: var(--c-brand); }
.tag small { opacity: .75; }
.on-card { position: relative; z-index: 1; width: fit-content; }
.result { display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .8rem; min-height: 42px; margin: .8rem 0 0; color: var(--c-muted); }
.card-action { position: absolute; top: .6rem; right: .6rem; z-index: 1; display: flex; gap: .1rem; }
.project-icon { display: inline-grid; place-items: center; width: 42px; height: 42px; border-radius: 50%; background: rgba(255, 255, 255, .7); color: var(--c-brand); margin-bottom: 1rem; }
.project-list .card > a { display: block; padding-right: 0; overflow-wrap: anywhere; }
.project-list .meta { font-size: .82rem; }
.editing label:first-child { margin-top: 0; }
.problem { color: var(--c-danger) !important; font-weight: 600; }
@media (max-width: 500px) { .library-filter { grid-template-columns: 1fr 1fr; } }
</style>
