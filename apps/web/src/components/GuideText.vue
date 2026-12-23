<script setup lang="ts">
// A guide sentence: plain text, interface labels in bold and internal links. No HTML is ever injected.
import { computed } from 'vue'
import { guidePieces } from '../i18n/guide'
import { guideText } from '../i18n/guideUi'
import { locale } from '../i18n'

const props = defineProps<{ text: Parameters<typeof guideText>[0] }>()
const pieces = computed(() => guidePieces(guideText(props.text, locale.value), locale.value))
</script>

<template>
  <template v-for="(piece, index) in pieces" :key="index"><RouterLink v-if="piece.to" :to="piece.to">{{ piece.text }}</RouterLink><strong
    v-else-if="piece.kind === 'label'">{{ piece.text }}</strong><template v-else>{{ piece.text }}</template></template>
</template>
