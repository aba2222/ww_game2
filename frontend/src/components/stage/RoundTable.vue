<script setup lang="ts">
import { Crown, Bot, Skull, Info } from 'lucide-vue-next'
import { computed } from 'vue'
import { NOTEBOOK_MARK_META, useNotebookStore } from '../../stores/notebookStore'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'
import type { Seat } from '../../types/game'
import CharacterPortrait from './CharacterPortrait.vue'

defineProps<{
  isNight?: boolean
}>()

const game = useGameStore()
const ui = useUiStore()
const notebook = useNotebookStore()

function seatPositionStyle(index: number, total: number) {
  // Tuned horseshoe geometry that keeps seats clear of top bar, VN box, central portrait, and flanks at 12p
  const startDeg = total > 8 ? 136 : 154
  const spanDeg = total > 8 ? 268 : 232
  const deg = total === 1 ? 270 : startDeg + (index / (total - 1)) * spanDeg
  const rad = (deg * Math.PI) / 180
  const rx = total > 8 ? 43.5 : 37.5
  const ry = total > 8 ? 39 : 33
  const cy = total > 8 ? 52 : 50
  const x = 50 + Math.cos(rad) * rx
  const y = cy + Math.sin(rad) * ry
  return {
    left: `${x}%`,
    top: `${y}%`,
    transform: 'translate(-50%, -50%)',
  }
}

const isSelectingTarget = computed(
  () => game.permissions.can_act && game.permissions.action_purpose !== 'sheriff_order'
)

function isSelectable(seatId: number) {
  return isSelectingTarget.value && game.permissions.valid_targets.includes(seatId)
}

function handleSeatClick(seat: Seat) {
  if (game.phase === 'lobby') {
    ui.inspectedSeatId = seat.seat_id
    return
  }
  if (isSelectable(seat.seat_id)) {
    if (game.permissions.action_purpose === 'night_dancer') {
      ui.toggleDanceTarget(seat.seat_id)
      return
    }
    if (ui.pendingTarget === seat.seat_id) {
      ui.pendingTarget = null
      game.sendWs({ type: 'action', target: seat.seat_id })
      ui.showToast(`已提交目标：${seat.seat_id}号`)
      return
    }
    ui.pendingTarget = seat.seat_id
    return
  }
  ui.inspectedSeatId = seat.seat_id
}

function openInspector(seat: Seat, ev: Event) {
  ev.stopPropagation()
  ui.inspectedSeatId = seat.seat_id
}

function markBadge(seatId: number) {
  const m = notebook.getEntry(seatId).mark
  return m ? NOTEBOOK_MARK_META[m] : null
}

function toneClass(tone: string) {
  if (tone === 'emerald') return 'bg-[var(--accent-emerald-soft)] text-[var(--accent-emerald)]'
  if (tone === 'gold') return 'bg-[var(--accent-gold-soft)] text-[var(--accent-gold)]'
  if (tone === 'crimson') return 'bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)]'
  if (tone === 'ice') return 'bg-[var(--accent-ice-soft)] text-[var(--accent-ice)]'
  return 'bg-[var(--glass-surface-subtle)] text-[var(--text-secondary)]'
}
</script>

<template>
  <div class="relative w-full h-full">
    <!-- Desktop Elliptical Horseshoe Table -->
    <div class="hidden md:block relative w-full h-full">
      <div
        v-for="(seat, idx) in game.seats"
        :key="seat.seat_id"
        class="absolute select-none cursor-pointer group"
        :class="game.seats.length > 9 ? 'w-[86px] lg:w-[92px]' : 'w-[102px] lg:w-[108px]'"
        :style="seatPositionStyle(idx, game.seats.length)"
        @click="handleSeatClick(seat)"
        @contextmenu.prevent="openInspector(seat, $event)"
      >
        <div
          class="speaker-ring relative rounded-2xl p-1.5 transition-transform duration-200 ease-out"
          :class="[
            seat.seat_id === game.currentSpeaker ? 'is-active scale-105' : 'group-hover:scale-[1.03]',
            ui.pendingTarget === seat.seat_id || ui.pendingDanceTargets.includes(seat.seat_id) ? 'ring-2 ring-[var(--accent-gold)]' : '',
            isSelectable(seat.seat_id) && ui.pendingTarget !== seat.seat_id && !ui.pendingDanceTargets.includes(seat.seat_id) ? 'ring-1 ring-[var(--accent-ice)]/75' : '',
            seat.alive ? 'ec-glass' : 'ec-glass opacity-45 grayscale',
          ]"
        >
          <!-- Avatar Frame -->
          <div class="relative w-full aspect-square rounded-xl overflow-hidden bg-[var(--bg-elevated)]/60">
            <CharacterPortrait
              :character-id="seat.character_id"
              :expression="seat.expression"
              :is-night="isNight"
              size="md"
            />
            <span class="absolute top-1 left-1 px-1.5 py-0.5 rounded-md text-[10px] font-bold tabular-nums bg-[#0b0e18]/78 border border-[var(--accent-gold)]/45 text-[var(--accent-gold)]">
              {{ String(seat.seat_id).padStart(2, '0') }}
            </span>
            <span
              v-if="ui.pendingDanceTargets.includes(seat.seat_id)"
              class="absolute top-1 right-1 px-1.5 py-0.5 rounded-md text-[9px] font-bold bg-[var(--accent-gold)] text-[#101522]"
            >
              舞池
            </span>

            <!-- Info Inspector Button (works even while targeting!) -->
            <button
              type="button"
              title="查看资料与推理笔记（也可右键）"
              class="absolute bottom-1 right-1 w-5 h-5 rounded-full grid place-items-center bg-black/50 text-[#f3f1ea]/90 opacity-0 group-hover:opacity-100 transition-opacity cursor-pointer"
              @click="openInspector(seat, $event)"
            >
              <Info class="w-3 h-3" />
            </button>

            <span
              v-if="seat.sheriff"
              class="absolute top-1 right-1 w-5 h-5 rounded-full grid place-items-center bg-[var(--accent-gold)] text-[#101522]"
              title="警长 (1.5票)"
            >
              <Crown class="w-3 h-3" />
            </span>
            <span
              v-else-if="seat.is_ai"
              class="absolute top-1 right-1 px-1 py-0.5 rounded-md bg-black/50 text-[#f3f1ea]/90 text-[9px] flex items-center gap-0.5"
            >
              <Bot class="w-2.5 h-2.5" />
            </span>

            <div
              v-if="!seat.alive"
              class="absolute inset-0 bg-black/50 grid place-items-center text-[#f3f1ea]"
            >
              <Skull class="w-5 h-5 opacity-85" />
            </div>
          </div>

          <!-- Name & Minimal Tags -->
          <div class="mt-1.5 text-center px-0.5">
            <div class="text-[11px] font-semibold truncate text-[var(--text-primary)]">
              {{ seat.name || '空位' }}<span v-if="seat.seat_id === game.mySeatId" class="text-[var(--accent-ice)]">·你</span>
            </div>
            <div class="mt-0.5 flex items-center justify-center gap-1 min-h-[15px] flex-wrap">
              <span
                v-if="seat.idiot_revealed"
                class="px-1 rounded text-[9px] font-semibold bg-[var(--accent-gold-soft)] text-[var(--accent-gold)]"
              >白痴(无票)</span>
              <span
                v-else-if="seat.seat_id === game.aiThinkingSeat"
                class="px-1 rounded text-[9px] font-semibold bg-[var(--accent-ice-soft)] text-[var(--accent-ice)]"
              >思考中</span>
              <span
                v-else-if="game.permissions.my_submitted_action === seat.seat_id"
                class="px-1 rounded text-[9px] font-semibold bg-[var(--accent-emerald-soft)] text-[var(--accent-emerald)]"
              >已投</span>
              <span
                v-else-if="seat.seer_verdict === 'good'"
                class="px-1 rounded text-[9px] font-semibold bg-[var(--accent-emerald-soft)] text-[var(--accent-emerald)]"
              >金水</span>
              <span
                v-else-if="seat.seer_verdict === 'wolf'"
                class="px-1 rounded text-[9px] font-semibold bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)]"
              >查杀</span>
              <span
                v-else-if="seat.wolf_ally && seat.seat_id !== game.mySeatId"
                class="px-1 rounded text-[9px] font-semibold bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)]"
              >狼队友</span>
              <span
                v-else-if="seat.role_name && (game.isSpectator || game.phase === 'game_over' || game.clock.god_view_enabled)"
                class="px-1 rounded text-[9px] font-semibold bg-[var(--glass-surface-subtle)] text-[var(--text-secondary)]"
              >{{ seat.role_name }}</span>
              <span
                v-else-if="markBadge(seat.seat_id)"
                class="px-1 rounded text-[9px] font-semibold"
                :class="toneClass(markBadge(seat.seat_id)!.tone)"
              >{{ markBadge(seat.seat_id)!.label }}</span>
              <span
                v-else-if="seat.is_candidate && game.phase.startsWith('sheriff')"
                class="px-1 rounded text-[9px] font-semibold bg-[var(--accent-gold-soft)] text-[var(--accent-gold)]"
              >竞选</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Mobile Compact Grid -->
    <div class="md:hidden grid grid-cols-3 sm:grid-cols-4 gap-2 px-3 pt-2 pb-1 overflow-y-auto max-h-[210px]">
      <div
        v-for="seat in game.seats"
        :key="`m-${seat.seat_id}`"
        class="speaker-ring relative rounded-xl p-1.5 cursor-pointer"
        :class="[
          seat.seat_id === game.currentSpeaker ? 'is-active' : '',
          ui.pendingTarget === seat.seat_id ? 'ring-2 ring-[var(--accent-gold)]' : '',
          seat.alive ? 'ec-glass' : 'ec-glass opacity-45 grayscale',
        ]"
        @click="handleSeatClick(seat)"
        @contextmenu.prevent="openInspector(seat, $event)"
      >
        <div class="flex items-center gap-1.5">
          <div class="relative w-8 h-8 rounded-lg overflow-hidden shrink-0 bg-[var(--bg-elevated)]/60">
            <CharacterPortrait :character-id="seat.character_id" :expression="seat.expression" :is-night="isNight" size="sm" />
          </div>
          <div class="min-w-0 flex-1">
            <div class="text-[10px] font-bold tabular-nums truncate">
              {{ seat.seat_id }} {{ seat.name || '空位' }}
            </div>
            <div class="text-[9px] text-[var(--text-muted)] truncate">
              {{ !seat.alive ? '出局' : (seat.role_name && (game.isSpectator || game.phase === 'game_over' || game.clock.god_view_enabled) ? seat.role_name : (seat.idiot_revealed ? '白痴(无票)' : (seat.sheriff ? '警长' : (seat.seat_id === game.aiThinkingSeat ? '思考中' : (seat.seat_id === game.mySeatId ? '你' : '存活'))))) }}
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
