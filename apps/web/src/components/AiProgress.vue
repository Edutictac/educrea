<script setup lang="ts">
// Visible progress while the AI works. Steps follow real events from the API when they exist (assistant stream);
// without events (first version, DUA) only an honest «working» step and the elapsed time are shown.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { intlLocale, t } from '../i18n'

import type { AiStage } from '../services/aiProgress'
import { waitText, type WaitRange } from '../services/waitTime'
const props = defineProps<{ stage?: AiStage; ai?: string; passages?: number; chars?: number; retry?: boolean; simple?: boolean; label?: string
  wait?: WaitRange | null; canLeave?: boolean  // wait: null = no data; canLeave: closing the page loses nothing
  section?: { index: number; total: number; title: string; done: number } }>()

const started = Date.now()
const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | undefined
onMounted(() => { timer = setInterval(() => { now.value = Date.now() }, 1000) })
const late = computed(() => !!props.wait && seconds.value > props.wait.max)
// Closing the page cancels the generation: ask first, like with unsaved changes.
function warn(event: BeforeUnloadEvent) { if (!props.canLeave) event.preventDefault() }
onMounted(() => window.addEventListener('beforeunload', warn))
onBeforeUnmount(() => {
  clearInterval(timer); clearTimeout(first)
  window.removeEventListener('beforeunload', warn)
  // Whoever went to another tab meanwhile sees in its title that this one has finished.
  if (!document.hidden) return
  document.title = `● ${document.title}`
  document.addEventListener('visibilitychange', () => { document.title = document.title.replace(/^● /, '') }, { once: true })
})
const seconds = computed(() => Math.floor((now.value - started) / 1000))
const elapsed = computed(() => `${Math.floor(seconds.value / 60)}:${String(seconds.value % 60).padStart(2, '0')}`)

const order: AiStage[] = ['preparing', 'consulting', 'thinking', 'writing', 'reviewing']
const steps = computed(() => {
  const current = order.indexOf(props.stage ?? 'preparing')
  return order.filter(step => (step !== 'consulting' && step !== 'reviewing') || props.stage === step)
    .map(step => ({ step, state: order.indexOf(step) < current ? 'done' : order.indexOf(step) === current ? 'current' : 'todo' }))
})
function text(step: AiStage): string {
  if (step === 'preparing') return props.passages ? `${t('progressPreparing')} (${props.passages} ${t('fragments')})` : t('progressPreparing')
  if (step === 'consulting') return t('progressConsulting')
  if (step === 'thinking') return props.ai ? `${t('progressThinking')} · ${props.ai}` : t('progressThinking')
  if (step === 'reviewing') return t('progressReviewing')
  return props.chars ? `${t('progressWriting')} · ${props.chars.toLocaleString(intlLocale())} ${t('characters')}` : t('progressWriting')
}
// Announce stage changes once (the clock is hidden from screen readers so they are not flooded).
const announcement = ref('')
let said = false  // the expected time, only once
function announce() {
  announcement.value = props.section ? `${t('progressSection')} ${props.section.index} / ${props.section.total}: ${props.section.title}`
    : props.simple ? (props.label ?? t('progressWorking')) : text(props.stage ?? 'preparing')
  if (props.wait !== undefined && !said) announcement.value = `${announcement.value.replace(/[.…]+$/, '')}. ${waitText(props.wait)}`
  said = true
}
watch(() => [props.stage, props.retry, props.section?.index], () => { if (said) announce() })  // not before the first one, which would be read twice
// Screen readers read what changes in a status region, not the text it is born with.
let first: ReturnType<typeof setTimeout> | undefined
onMounted(() => { first = setTimeout(announce, 100) })
</script>

<template>
  <div class="ai-progress">
    <div class="ai-progress-head">
      <span class="spinner" aria-hidden="true"></span>
      <strong>{{ simple ? (label ?? t('progressWorking')) : t('progressTitle') }}</strong>
      <span class="clock" aria-hidden="true">{{ elapsed }}</span>
    </div>
    <p v-if="wait !== undefined" class="wait">{{ late ? t('waitLonger') : waitText(wait) }} <template v-if="!canLeave">{{ t('waitKeepOpen') }}</template></p>
    <p v-if="retry" class="hint">{{ t('progressRetry') }}</p>
    <div v-if="section" class="section-progress">
      <p><strong>{{ t('progressSection') }} {{ section.index }} {{ t('progressOf') }} {{ section.total }}</strong> · {{ section.title }}</p>
      <div class="bar" aria-hidden="true"><span :style="{ width: `${Math.round(100 * section.done / section.total)}%` }"></span></div>
    </div>
    <ol v-if="!simple" class="ai-steps">
      <li v-for="item in steps" :key="item.step" :class="item.state">
        <span class="dot" aria-hidden="true">{{ item.state === 'done' ? '✓' : '' }}</span>{{ text(item.step) }}
      </li>
    </ol>
    <p v-if="wait === undefined && seconds >= 25 && (simple || stage === 'thinking' || stage === 'preparing')" class="hint">{{ t('progressSlow') }}</p>
    <p class="sr-only" role="status" aria-live="polite">{{ announcement }}</p>
  </div>
</template>

<style scoped>
.ai-progress { border: 1px solid var(--c-brand-100); background: var(--c-brand-50); border-radius: var(--radius); padding: .8rem 1rem; margin: .8rem 0; }
.ai-progress-head { display: flex; align-items: center; gap: .6rem; }
.ai-progress-head .clock { margin-left: auto; font-variant-numeric: tabular-nums; color: var(--c-muted); font-size: .9rem; }
.wait { margin: .5rem 0 0; }
.spinner { width: 20px; height: 20px; flex: none; border-radius: 50%; border: 3px solid var(--c-brand-100); border-top-color: var(--c-brand); animation: spin .9s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.section-progress p { margin: .5rem 0 .3rem; }
.bar { height: 8px; border-radius: 999px; background: var(--c-brand-100); overflow: hidden; }
.bar span { display: block; height: 100%; background: var(--c-brand); transition: width .3s; }
.ai-steps { list-style: none; padding: 0; margin: .6rem 0 0; display: grid; gap: .35rem; }
.ai-steps li { display: flex; align-items: center; gap: .5rem; color: var(--c-muted); font-size: .93rem; }
.ai-steps li.current { color: var(--c-brand-700); font-weight: 600; }
.ai-steps li.done { color: var(--c-ok); }
.dot { width: 18px; height: 18px; flex: none; border-radius: 50%; display: grid; place-items: center; font-size: .7rem; border: 2px solid var(--c-line-2); }
.ai-steps li.done .dot { background: var(--c-ok); border-color: var(--c-ok); color: #fff; }
.ai-steps li.current .dot { border-color: var(--c-brand); animation: pulse 1.2s ease-in-out infinite; }
@keyframes pulse { 50% { box-shadow: 0 0 0 4px var(--c-brand-100); } }
@media (prefers-reduced-motion: reduce) { .spinner, .ai-steps li.current .dot { animation: none; } }
</style>
