<script setup lang="ts">
import { computed, ref } from 'vue'
import { t } from '../i18n'
import { keepFocus } from '../services/keepFocus'
import { downloadFile } from '../services/download'
import { GAMES, gameUrl, type Game } from '../services/paperGames'
import AppIcon from './AppIcon.vue'

const props = defineProps<{ projectId: string }>()
const game = ref<Game>('memory')
const seed = ref<number | ''>(1)
const cards = ref<number | ''>(24)
const busy = ref(false)
const error = ref('')
const done = ref(false)
const valid = computed(() => Number.isInteger(seed.value) && Number(seed.value) >= 1 && Number(seed.value) <= 9999
  && (game.value !== 'bingo' || (Number.isInteger(cards.value) && Number(cards.value) >= 2 && Number(cards.value) <= 40)))

async function download(format: 'pdf' | 'html') {
  const restoreFocus = keepFocus()
  if (busy.value || !valid.value) return
  busy.value = true; error.value = ''; done.value = false
  try { await downloadFile(gameUrl(props.projectId, format, game.value, Number(seed.value), Number(cards.value))); done.value = true }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { busy.value = false; await restoreFocus() }
}
</script>

<template>
  <div>
    <h3>{{ t('gamesTitle') }}</h3>
    <p class="hint">{{ t('gamesIntro') }}</p>
    <div class="form-grid">
      <label>{{ t('gamesChoose') }}<select v-model="game" @change="done = false; error = ''">
        <option v-for="item in GAMES" :key="item" :value="item">{{ t(`game_${item}`) }}</option></select></label>
      <label v-if="game === 'bingo'">{{ t('gamesCards') }}<input v-model.number="cards" type="number" min="2" max="40" /></label>
      <label>{{ t('gamesDeal') }}<input v-model.number="seed" type="number" min="1" max="9999" aria-describedby="deal-hint" /></label>
      <p id="deal-hint" class="hint full">{{ t('gamesDealHint') }}</p>
    </div>
    <div class="actions"><button type="button" class="secondary" :disabled="busy || !valid" @click="download('pdf')">
      <AppIcon name="puzzle" :size="18" />{{ busy ? t('gamesWorking') : t('gamesPdf') }}</button>
      <button type="button" class="secondary" :disabled="busy || !valid" @click="download('html')">HTML</button></div>
    <div role="status"><p v-if="done" class="notice ok">{{ t('gamesReady') }}</p></div>
    <p v-if="error" role="alert">{{ error }}</p>
  </div>
</template>
