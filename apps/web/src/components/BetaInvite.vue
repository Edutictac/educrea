<script setup lang="ts">
// Way in to the beta request. Nothing for accounts that already have the included AI.
import { computed, onMounted, ref, watch } from 'vue'
import { t } from '../i18n'
import { betaWaitlistStatus } from '../services/ai'
import { betaInvite, type BetaInviteState } from '../services/betaInvite'
import { useAuthStore, type User } from '../stores/auth'

defineProps<{ explain?: boolean }>()
const auth = useAuthStore()
// The public cover never opens a session, so there it only looks for an existing one: no guest is created.
const found = ref<User | null>(null)
const looked = ref(false)
const user = computed(() => auth.ready ? auth.user : found.value)
const known = computed(() => auth.ready || looked.value)
const request = ref<string | null | undefined>(undefined)
onMounted(async () => {
  if (auth.ready) return
  found.value = await fetch('/api/auth/me', { credentials: 'same-origin' })
    .then(async response => response.ok ? (await response.json() as { user: User }).user : null).catch(() => null)
  looked.value = true
})
watch(() => user.value?.id, async id => {
  request.value = undefined
  if (!id || user.value?.is_guest || user.value?.included_ai_authorized) return
  // If the status cannot be read, offer the button: the request page shows the real state.
  const status = await betaWaitlistStatus().then(result => result.status ?? null).catch(() => null)
  if (id === user.value?.id) request.value = status
}, { immediate: true })
const state = computed<BetaInviteState>(() => betaInvite(known.value, user.value, request.value))
</script>

<template>
  <div v-if="state !== 'hidden'" class="beta-invite" :class="{ notice: explain }">
    <p v-if="state === 'pending'">{{ t('betaInvitePending') }} <RouterLink to="/beta">{{ t('betaInviteStatus') }}</RouterLink></p>
    <template v-else>
      <p v-if="explain">{{ t('betaInviteText') }}</p>
      <RouterLink class="button" to="/beta">{{ t('betaRequestAccess') }}</RouterLink>
    </template>
  </div>
</template>

<style scoped>
.beta-invite { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: .6rem 1.2rem; }
.beta-invite p { margin: 0; }
.beta-invite.notice p { flex: 1 1 260px; }
.beta-invite:not(.notice) { margin-top: .8rem; }
</style>
