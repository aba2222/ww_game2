<script setup lang="ts">
import { ref, watch } from 'vue'
import { useGameFX } from '../../composables/useGameFX'
import { useGameStore } from '../../stores/gameStore'
import RoleCard from '../fx/RoleCard.vue'

const game = useGameStore()
const fx = useGameFX()
const flipped = ref(false)
const dismissed = ref(false)
const shineTick = ref(0)

watch(
  () => [game.phase, game.roomCode] as const,
  ([p, code]) => {
    if (p === 'reveal') {
      dismissed.value = false
      const key = `${code}_${game.mySeatId ?? 0}`
      if (fx.hasRevealed(key) && !game.isDemoMode) {
        flipped.value = true
        shineTick.value += 1
        return
      }
      fx.markRevealed(key)
      flipped.value = false
      window.setTimeout(() => {
        flipped.value = true
        window.setTimeout(() => {
          shineTick.value += 1
        }, 320)
      }, 360)
    }
  },
  { immediate: true }
)
</script>

<template>
  <div
    v-if="game.phase === 'reveal' && game.myRole && !dismissed"
    class="fixed inset-0 z-[65] flex flex-col items-center justify-center bg-black/62 backdrop-blur-sm p-4 gap-4"
    @click.self="dismissed = true"
  >
    <!-- Pre-baked radial gold column behind card (pure static gradient + opacity) -->
    <div
      class="absolute inset-0 pointer-events-none"
      style="background: radial-gradient(ellipse 36% 62% at 50% 48%, rgba(232,199,123,0.18) 0%, transparent 72%)"
    />

    <div class="flip-perspective relative w-[276px] sm:w-[300px] aspect-[2/3] cursor-pointer" @click="flipped = !flipped">
      <div class="flip-inner relative w-full h-full" :class="{ 'is-flipped': flipped }">
        <!-- Front: Astral Express Ticket (命途车票) -->
        <div class="flip-face ec-glass-strong absolute inset-0 rounded-[24px] p-3 flex">
          <div class="flex-1 rounded-[18px] border border-[var(--accent-gold)]/55 flex flex-col items-center justify-between p-5 text-center">
            <div class="text-[10px] font-bold tracking-[0.26em] text-[var(--accent-gold)]">ASTRAL EXPRESS</div>
            <div class="flex flex-col items-center gap-3">
              <div class="w-20 h-20 rounded-full bg-[var(--accent-gold-soft)] border border-[var(--accent-gold)]/55 grid place-items-center text-[var(--accent-gold)]">
                <svg class="w-11 h-11" viewBox="0 0 36 36" fill="none" aria-hidden="true">
                  <circle cx="18" cy="18" r="14" stroke="currentColor" stroke-width="1.2" stroke-dasharray="3 4" stroke-opacity="0.7" />
                  <path d="M18 4 Q19.5 16.5 32 18 Q19.5 19.5 18 32 Q16.5 19.5 4 18 Q16.5 16.5 18 4 Z" fill="currentColor" />
                </svg>
              </div>
              <h2 class="font-display text-xl font-bold tracking-widest">命途揭晓</h2>
              <p class="text-[11px] text-[var(--text-muted)]">正在检票跃迁...</p>
            </div>
            <div class="hsr-divider" />
          </div>
        </div>

        <!-- Back: Light-Cone RoleCard -->
        <div class="flip-face flip-back absolute inset-0">
          <RoleCard :role-key="game.myRole.key" :interactive="true" :shine-trigger="shineTick" />
        </div>
      </div>
    </div>

    <div class="relative z-10 flex items-center gap-3 text-[11px] text-[var(--text-secondary)]">
      <span class="tabular-nums text-[var(--accent-gold)]">{{ game.remainingSeconds }} 秒后驶入暗夜</span>
      <button
        type="button"
        class="px-3 py-1 rounded-full border border-[var(--glass-border-strong)] bg-[var(--glass-surface-strong)] cursor-pointer hover:text-[var(--text-primary)]"
        @click="dismissed = true"
      >
        收起卡面
      </button>
    </div>
  </div>
</template>
