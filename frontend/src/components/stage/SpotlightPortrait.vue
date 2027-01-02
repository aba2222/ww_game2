<script setup lang="ts">
import { Motion } from 'motion-v'
import { computed } from 'vue'
import { useGameStore } from '../../stores/gameStore'
import CharacterPortrait from './CharacterPortrait.vue'

defineProps<{
  isNight?: boolean
}>()

const game = useGameStore()

const spotlightSeat = computed(() => {
  if (game.currentSpeakerSeat) return game.currentSpeakerSeat
  if (game.latestDialogue?.seat_id) {
    return game.seats.find((s) => s.seat_id === game.latestDialogue?.seat_id) ?? null
  }
  return null
})

const moodLabel = computed(() => {
  if (!spotlightSeat.value) return ''
  if (spotlightSeat.value.seat_id === game.aiThinkingSeat) return '沉思分析'
  const expr = spotlightSeat.value.expression
  if (expr === 'surprised') return '神色一惊'
  if (expr === 'serious') return '严肃质询'
  if (expr === 'smile') return '从容微笑'
  if (expr === 'thinking') return '审慎推演'
  if (spotlightSeat.value.seat_id === game.currentSpeaker) return '正在发言'
  return '上一发言'
})

const frameBorderClass = computed(() => {
  const expr = spotlightSeat.value?.expression
  if (expr === 'serious' || game.phase === 'challenge_response') return 'border-[var(--accent-crimson)]/75'
  if (expr === 'surprised') return 'border-[var(--accent-ice)]/80'
  if (expr === 'smile') return 'border-[var(--accent-emerald)]/65'
  return 'border-[var(--accent-gold)]/55'
})
</script>

<template>
  <div class="absolute inset-0 pointer-events-none flex items-end justify-center pb-[196px] md:pb-[206px]">
    <Motion
      v-if="spotlightSeat"
      :key="spotlightSeat.seat_id"
      :initial="game.isHydrating ? false : { opacity: 0, y: 12 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }"
      class="flex flex-col items-center"
    >
      <div
        class="relative w-[156px] h-[196px] md:w-[198px] md:h-[248px] rounded-2xl overflow-hidden border bg-[#0b0e18]/75 shadow-[0_14px_30px_rgba(0,0,0,0.42)] transition-colors duration-300"
        :class="frameBorderClass"
      >
        <CharacterPortrait
          :character-id="spotlightSeat.character_id"
          :expression="spotlightSeat.expression"
          :is-night="isNight"
          size="bust"
        />
        <div class="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-[#0b0e18]/90 via-[#0b0e18]/30 to-transparent" />
      </div>
      <div class="ec-glass-strong rounded-full px-3.5 py-1 -mt-3 flex items-center gap-2 text-[11px]">
        <span class="text-[var(--accent-gold)] text-[10px]">✦</span>
        <span class="font-display font-bold text-[var(--text-primary)]">
          {{ String(spotlightSeat.seat_id).padStart(2, '0') }} · {{ spotlightSeat.name }}
        </span>
        <span class="text-[10px] text-[var(--accent-ice)]">{{ moodLabel }}</span>
      </div>
    </Motion>
  </div>
</template>
