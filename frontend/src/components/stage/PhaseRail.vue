<script setup lang="ts">
import { computed } from 'vue'
import { FastForward, GitBranch, RefreshCw } from 'lucide-vue-next'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'

const game = useGameStore()
const ui = useUiStore()

const nodes: Array<{ key: string; label: string }> = [
  { key: 'night', label: '夜间' },
  { key: 'dawn', label: '破晓' },
  { key: 'speech', label: '发言' },
  { key: 'vote', label: '投票' },
  { key: 'exile', label: '放逐' },
]

const stageIndex = computed(() => {
  const st = game.phaseProgress?.stage
  if (!st) return -1
  if (st === 'over') return 5
  return nodes.findIndex((n) => n.key === st)
})

const speakerName = computed(() => {
  if (game.phaseProgress?.masked) return '暗夜遮罩'
  if (!game.currentSpeaker) return ''
  const s = game.seats.find((x) => x.seat_id === game.currentSpeaker)
  return s ? `${String(s.seat_id).padStart(2, '0')} ${s.name}` : `${game.currentSpeaker}号`
})

const turnsText = computed(() => {
  const t = game.phaseProgress?.turns_until_me
  if (game.phaseProgress?.masked || t === null || t === undefined) return ''
  if (t === 0) return '当前轮到你'
  return `距你发言 ${t} 位`
})
</script>

<template>
  <div
    v-if="game.phase !== 'lobby' && game.phase !== 'game_over'"
    class="relative z-30 flex items-center justify-center px-3 pt-1"
    :class="ui.drawerOpen ? 'lg:pr-[336px]' : ''"
  >
    <div class="ec-glass rounded-full px-3 py-1 flex items-center gap-2 text-[10px] flex-wrap justify-center max-w-[96vw]">
      <span
        v-if="game.branchOrigin"
        class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[var(--accent-gold-soft)] text-[var(--accent-gold)] border border-[var(--accent-gold)]/40 font-semibold"
      >
        <GitBranch class="w-3 h-3" /> 岔轨 · {{ game.branchOrigin.label }}
      </span>

      <div class="flex items-center gap-1">
        <template v-for="(node, idx) in nodes" :key="node.key">
          <span
            class="px-1.5 py-0.5 rounded-full transition-colors tabular-nums"
            :class="
              idx === stageIndex
                ? 'bg-[var(--accent-gold)] text-[#101522] font-bold'
                : (idx < stageIndex ? 'text-[var(--accent-gold)]' : 'text-[var(--text-muted)]')
            "
          >
            {{ node.label }}
          </span>
          <span v-if="idx < nodes.length - 1" class="w-3 h-px bg-[var(--glass-border-strong)]" />
        </template>
      </div>

      <span v-if="speakerName" class="text-[var(--text-secondary)]">
        <span class="text-[var(--text-muted)]">·</span> {{ speakerName }}
      </span>
      <span v-if="turnsText" class="text-[var(--accent-ice)] font-semibold">
        {{ turnsText }}
      </span>
      <span v-if="game.phaseProgress?.my_submitted" class="text-[var(--accent-emerald)] font-semibold">
        已提交
      </span>
      <span v-if="game.syncing" class="inline-flex items-center gap-1 text-[var(--accent-gold)]">
        <RefreshCw class="w-3 h-3 animate-spin" /> 同步中
      </span>

      <button
        v-if="game.clock.can_control_clock && !game.isSpectator && !game.isDemoMode && game.seats.find((s) => s.seat_id === game.mySeatId)?.alive"
        type="button"
        class="inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full border border-[var(--accent-gold)]/40 text-[var(--accent-gold)] cursor-pointer hover:bg-[var(--accent-gold-soft)]"
        @click="game.sendClockControl('skip_to_human_turn', !game.clock.skip_to_human_turn)"
      >
        <FastForward class="w-3 h-3" /> {{ game.clock.skip_to_human_turn ? '快进中' : '跳至我' }}
      </button>
    </div>
  </div>
</template>
