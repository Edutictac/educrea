<script lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
// Shared by all the videos on the page: opening one closes the other, so that two never sound at once.
const open = ref<string | null>(null)
</script>

<script setup lang="ts">
import { videoFor, type Video } from '../i18n/guide'
import { guideText, guideUi } from '../i18n/guideUi'
import { locale } from '../i18n'

const props = defineProps<{ name: Video; title: string }>()
const video = computed(() => videoFor(props.name, locale.value))
const playing = computed(() => open.value === props.name)
function close() { if (playing.value) open.value = null }
const frame = ref<HTMLIFrameElement | null>(null)
watch(() => video.value.embed, close)
onBeforeUnmount(close)
async function play() { open.value = props.name; await nextTick(); frame.value?.focus() }
</script>

<template>
  <div class="guide-video">
    <iframe v-if="playing" ref="frame" :src="video.embed" :title="`${guideText(guideUi.watch, locale)}: ${title}`"
      sandbox="allow-same-origin allow-scripts allow-popups" allow="autoplay; fullscreen" allowfullscreen referrerpolicy="no-referrer" />
    <button v-else type="button" class="secondary" @click="play">
      <span class="play" aria-hidden="true">▶</span>
      <span><strong>{{ guideText(guideUi.watch, locale) }}</strong><span class="sr-only">: {{ title }}</span> · {{ video.length }}</span>
    </button>
    <p v-if="playing" class="hint"><a :href="video.page" target="_blank" rel="noopener noreferrer">{{ guideText(guideUi.openVideo, locale) }}</a></p>
  </div>
</template>

<style scoped>
.guide-video { margin: 0 0 1.2rem; }
.guide-video iframe { display: block; width: 100%; aspect-ratio: 16 / 9; border: 1px solid var(--c-line-2); border-radius: var(--radius); background: #000; }
.guide-video button { display: inline-flex; align-items: center; gap: .7rem; min-height: 48px; }
.play { font-size: .85rem; }
</style>
