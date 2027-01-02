import { defineStore } from 'pinia'
import { ref } from 'vue'
import { useAudioDirector } from '../composables/useAudioDirector'
import type { BannerPayload } from '../types/game'

export type ThemeMode = 'eclipse' | 'daylight'
export type DrawerTab = 'log' | 'claims' | 'compare' | 'votes' | 'notebook'

export interface CatchUpSummary {
  day: number
  count: number
  items: string[]
}

export const useUiStore = defineStore('ui', () => {
  const audio = useAudioDirector()
  const savedTheme = localStorage.getItem('ec-theme')
  const theme = ref<ThemeMode>(savedTheme === 'daylight' ? 'daylight' : 'eclipse')
  const lowEffects = ref(localStorage.getItem('ec-low-effects') === '1')
  const soundEnabled = ref(localStorage.getItem('ec-sound') !== '0')
  const ambienceEnabled = ref(localStorage.getItem('ec-ambience') !== '0')
  audio.setEnabled(soundEnabled.value)
  audio.setAmbienceEnabled(ambienceEnabled.value)

  const drawerOpen = ref(typeof window !== 'undefined' ? window.innerWidth >= 1200 : true)
  const activeDrawerTab = ref<DrawerTab>('log')
  const inspectedSeatId = ref<number | null>(null)
  const pendingTarget = ref<number | null>(null)
  const pendingDanceTargets = ref<number[]>([])
  const catchUpSummary = ref<CatchUpSummary | null>(null)

  function toggleDanceTarget(seatId: number) {
    const idx = pendingDanceTargets.value.indexOf(seatId)
    if (idx !== -1) {
      pendingDanceTargets.value.splice(idx, 1)
    } else if (pendingDanceTargets.value.length < 3) {
      pendingDanceTargets.value.push(seatId)
    } else {
      showToast('舞池最多只能选择 3 名玩家')
    }
  }

  const settingsOpen = ref(false)
  const aiSettingsOpen = ref(false)
  const rulesOpen = ref(false)
  const guideOpen = ref(false)
  const detonateOpen = ref(false)
  const roleCardViewerOpen = ref(false)
  const previewRoleKey = ref<string | null>(null)
  const reviewDismissed = ref(false)
  const unreadCount = ref(0)

  const banner = ref<BannerPayload | null>(null)
  const toast = ref('')
  const mentionDraft = ref('')

  let bannerTimer: number | null = null
  let toastTimer: number | null = null

  function applyDomFlags() {
    if (typeof document === 'undefined') return
    document.body.dataset.theme = theme.value
    document.body.dataset.lowEffects = lowEffects.value ? '1' : '0'
  }

  function setTheme(next: ThemeMode) {
    theme.value = next
    localStorage.setItem('ec-theme', next)
    applyDomFlags()
  }

  function setLowEffects(val: boolean) {
    lowEffects.value = val
    localStorage.setItem('ec-low-effects', val ? '1' : '0')
    applyDomFlags()
  }

  function toggleSound() {
    soundEnabled.value = !soundEnabled.value
    localStorage.setItem('ec-sound', soundEnabled.value ? '1' : '0')
    audio.setEnabled(soundEnabled.value)
    showToast(soundEnabled.value ? '已开启音效' : '已静音')
  }

  function setAmbience(val: boolean) {
    ambienceEnabled.value = val
    localStorage.setItem('ec-ambience', val ? '1' : '0')
    audio.setAmbienceEnabled(val)
  }

  function syncAudioScene(phase: string, clockSpeed = 1) {
    audio.syncScene(phase, clockSpeed)
  }

  function setAudioDucked(val: boolean) {
    audio.setDucked(val)
  }

  function showToast(text: string) {
    toast.value = text
    if (toastTimer) window.clearTimeout(toastTimer)
    toastTimer = window.setTimeout(() => {
      toast.value = ''
    }, 2400)
  }

  function showBanner(payload: BannerPayload) {
    banner.value = payload
    if (payload.sound) playSound(payload.sound)
    if (bannerTimer) window.clearTimeout(bannerTimer)
    bannerTimer = window.setTimeout(() => {
      banner.value = null
    }, 2800)
  }

  function playSound(effect: string, clockSpeed = 1) {
    if (!soundEnabled.value) return
    audio.playStinger(effect, clockSpeed)
  }

  function playUiSound(kind: 'click' | 'flip' | 'confirm' = 'click') {
    if (!soundEnabled.value) return
    audio.playUi(kind)
  }

  function queueMention(seatId: number) {
    mentionDraft.value = `@${seatId}号 `
  }

  applyDomFlags()

  return {
    theme,
    lowEffects,
    soundEnabled,
    ambienceEnabled,
    drawerOpen,
    activeDrawerTab,
    inspectedSeatId,
    pendingTarget,
    pendingDanceTargets,
    toggleDanceTarget,
    catchUpSummary,
    settingsOpen,
    aiSettingsOpen,
    rulesOpen,
    guideOpen,
    detonateOpen,
    roleCardViewerOpen,
    previewRoleKey,
    reviewDismissed,
    unreadCount,
    banner,
    toast,
    mentionDraft,
    setTheme,
    setLowEffects,
    toggleSound,
    setAmbience,
    syncAudioScene,
    setAudioDucked,
    showToast,
    showBanner,
    playSound,
    playUiSound,
    queueMention,
  }
})
