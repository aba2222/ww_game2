import { ref } from 'vue'

export interface CinematicPayload {
  id: string
  kind: 'night_warp' | 'day_dawn' | 'pk_duel' | 'game_victory'
  title: string
  subtitle: string
  tone: 'night' | 'day' | 'gold' | 'crimson' | 'emerald'
  durationMs: number
}

export interface CutInPayload {
  id: string
  roleKey: string
  title: string
  subtitle: string
  accent: string
  durationMs: number
}

const activeCinematic = ref<CinematicPayload | null>(null)
const activeCutIn = ref<CutInPayload | null>(null)
const cinematicQueue: CinematicPayload[] = []
const cutInQueue: CutInPayload[] = []
const seenEventKeys = new Set<string>()
const revealedRooms = new Set<string>()

let cinTimer: number | null = null
let cutTimer: number | null = null
let idCounter = 0

function nextId(prefix: string): string {
  idCounter += 1
  return `${prefix}_${Date.now()}_${idCounter}`
}

function prefersReducedMotion(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

function isLowEffects(): boolean {
  if (typeof document === 'undefined') return false
  return document.body.dataset.lowEffects === '1'
}

function scaleDuration(baseMs: number, clockSpeed: number): number {
  if (prefersReducedMotion()) return 0
  if (isLowEffects()) return Math.min(baseMs, 180)
  if (clockSpeed >= 4) return 0
  if (clockSpeed >= 2) return Math.round(baseMs * 0.5)
  return baseMs
}

function pumpCinematicQueue() {
  if (activeCinematic.value || !cinematicQueue.length) return
  const next = cinematicQueue.shift()!
  activeCinematic.value = next
  if (cinTimer) window.clearTimeout(cinTimer)
  cinTimer = window.setTimeout(() => {
    activeCinematic.value = null
    cinTimer = null
    pumpCinematicQueue()
  }, next.durationMs)
}

function pumpCutInQueue() {
  if (activeCutIn.value || !cutInQueue.length) return
  const next = cutInQueue.shift()!
  activeCutIn.value = next
  if (cutTimer) window.clearTimeout(cutTimer)
  cutTimer = window.setTimeout(() => {
    activeCutIn.value = null
    cutTimer = null
    pumpCutInQueue()
  }, next.durationMs)
}

export function useGameFX() {
  function enqueueCinematic(
    payload: Omit<CinematicPayload, 'id'>,
    opts: { dedupeKey?: string; clockSpeed?: number; force?: boolean } = {}
  ) {
    if (opts.dedupeKey) {
      if (seenEventKeys.has(opts.dedupeKey)) return
      seenEventKeys.add(opts.dedupeKey)
      if (seenEventKeys.size > 400) seenEventKeys.clear()
    }
    const dur = opts.force ? Math.max(payload.durationMs, 420) : scaleDuration(payload.durationMs, opts.clockSpeed ?? 1)
    if (dur <= 0) return
    cinematicQueue.push({ ...payload, durationMs: dur, id: nextId('cin') })
    pumpCinematicQueue()
  }

  function enqueueCutIn(
    payload: Omit<CutInPayload, 'id'>,
    opts: { dedupeKey?: string; clockSpeed?: number; force?: boolean } = {}
  ) {
    if (opts.dedupeKey) {
      if (seenEventKeys.has(opts.dedupeKey)) return
      seenEventKeys.add(opts.dedupeKey)
      if (seenEventKeys.size > 400) seenEventKeys.clear()
    }
    const baseDur = opts.force ? payload.durationMs : scaleDuration(payload.durationMs, opts.clockSpeed ?? 1)
    const dur = baseDur <= 0 ? (prefersReducedMotion() ? 0 : 280) : baseDur
    if (dur <= 0) return
    cutInQueue.push({ ...payload, durationMs: dur, id: nextId('cut') })
    pumpCutInQueue()
  }

  function skipCinematic() {
    if (cinTimer) {
      window.clearTimeout(cinTimer)
      cinTimer = null
    }
    activeCinematic.value = null
    cinematicQueue.length = 0
  }

  function skipCutIn() {
    if (cutTimer) {
      window.clearTimeout(cutTimer)
      cutTimer = null
    }
    activeCutIn.value = null
    cutInQueue.length = 0
  }

  function clearBlocking() {
    skipCinematic()
  }

  function markRevealed(key: string) {
    revealedRooms.add(key)
  }

  function hasRevealed(key: string): boolean {
    return revealedRooms.has(key)
  }

  return {
    activeCinematic,
    activeCutIn,
    enqueueCinematic,
    enqueueCutIn,
    skipCinematic,
    skipCutIn,
    clearBlocking,
    markRevealed,
    hasRevealed,
  }
}
