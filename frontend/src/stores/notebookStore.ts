import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { NotebookEntry, NotebookMark } from '../types/game'

export const NOTEBOOK_MARK_META: Record<Exclude<NotebookMark, ''>, { label: string; tone: string }> = {
  good: { label: '偏好', tone: 'emerald' },
  suspect: { label: '存疑', tone: 'gold' },
  wolf: { label: '偏狼', tone: 'crimson' },
  god: { label: '神职', tone: 'ice' },
  villager: { label: '平民', tone: 'neutral' },
}

export const useNotebookStore = defineStore('notebook', () => {
  const roomKey = ref('')
  const entries = ref<Record<number, NotebookEntry>>({})

  function loadForRoom(code: string) {
    roomKey.value = code
    if (!code) {
      entries.value = {}
      return
    }
    try {
      const raw = localStorage.getItem(`ec-notebook-${code}`)
      entries.value = raw ? JSON.parse(raw) : {}
    } catch {
      entries.value = {}
    }
  }

  function persist() {
    if (!roomKey.value) return
    try {
      localStorage.setItem(`ec-notebook-${roomKey.value}`, JSON.stringify(entries.value))
    } catch {
      // Ignore storage quota errors
    }
  }

  function getEntry(seatId: number): NotebookEntry {
    return entries.value[seatId] ?? { mark: '', note: '' }
  }

  function setMark(seatId: number, mark: NotebookMark) {
    const cur = getEntry(seatId)
    entries.value[seatId] = { ...cur, mark }
    persist()
  }

  function setNote(seatId: number, note: string) {
    const cur = getEntry(seatId)
    entries.value[seatId] = { ...cur, note }
    persist()
  }

  function clearSeat(seatId: number) {
    delete entries.value[seatId]
    persist()
  }

  return {
    entries,
    loadForRoom,
    getEntry,
    setMark,
    setNote,
    clearSeat,
  }
})
