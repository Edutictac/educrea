<script setup lang="ts">
import { ref } from 'vue'
import { t } from '../i18n'
import { keepFocus } from '../services/keepFocus'
import { convertToFicha } from '../services/templates'
import { useAuthStore } from '../stores/auth'

const props = defineProps<{ projectId: string; exists: boolean }>()
const emit = defineEmits<{ converted: [] }>()
const auth = useAuthStore()
const busy = ref(false)
const error = ref('')
const done = ref(false)

async function convert() {
  const restoreFocus = keepFocus()
  if (busy.value) return
  if (props.exists && !window.confirm(t('convertFichaReplace'))) return
  busy.value = true; error.value = ''; done.value = false
  try { await convertToFicha(props.projectId, auth.csrf); done.value = true; emit('converted') }
  catch (cause) { error.value = cause instanceof Error ? cause.message : t('error') }
  finally { busy.value = false; await restoreFocus() }
}
</script>

<template>
  <div>
    <h3>{{ t('convertFichaTitle') }}</h3>
    <p class="hint">{{ t('convertFichaIntro') }}</p>
    <div class="actions"><button type="button" class="secondary" :disabled="busy" @click="convert">
      {{ busy ? t('convertFichaBusy') : exists ? t('convertFichaAgain') : t('convertFicha') }}</button></div>
    <div role="status"><p v-if="done" class="notice ok">{{ t('convertFichaDone') }}</p></div>
    <p v-if="error" role="alert">{{ error }}</p>
  </div>
</template>
