<script setup lang="ts">
import { useGameFX } from '../../composables/useGameFX'

const fx = useGameFX()
</script>

<template>
  <Teleport to="body">
    <div
      v-if="fx.activeCinematic.value"
      :key="fx.activeCinematic.value.id"
      class="fixed inset-0 z-[70] flex items-center justify-center overflow-hidden select-none cursor-pointer"
      style="isolation: isolate"
      @click.stop="fx.skipCinematic()"
    >
      <!-- Night Warp: Star Rail streaks scaling out -->
      <template v-if="fx.activeCinematic.value.kind === 'night_warp'">
        <div
          class="absolute inset-0"
          style="background: radial-gradient(circle at 50% 48%, rgba(26,42,84,0.78) 0%, rgba(7,10,21,0.92) 78%)"
        />
        <svg
          viewBox="0 0 1440 900"
          class="absolute inset-0 w-full h-full pointer-events-none"
          style="animation: hsrWarpStreaks 780ms cubic-bezier(0.22, 1, 0.36, 1) forwards"
          preserveAspectRatio="xMidYMid slice"
        >
          <g stroke-linecap="round">
            <line x1="720" y1="450" x2="120" y2="120" stroke="#72d5ff" stroke-opacity="0.55" stroke-width="2" />
            <line x1="720" y1="450" x2="1320" y2="120" stroke="#e8c77b" stroke-opacity="0.58" stroke-width="2" />
            <line x1="720" y1="450" x2="80" y2="450" stroke="#e8c77b" stroke-opacity="0.45" stroke-width="1.6" />
            <line x1="720" y1="450" x2="1360" y2="450" stroke="#72d5ff" stroke-opacity="0.48" stroke-width="1.6" />
            <line x1="720" y1="450" x2="160" y2="780" stroke="#72d5ff" stroke-opacity="0.45" stroke-width="1.8" />
            <line x1="720" y1="450" x2="1280" y2="780" stroke="#e8c77b" stroke-opacity="0.5" stroke-width="1.8" />
            <line x1="720" y1="450" x2="480" y2="40" stroke="#fff4d6" stroke-opacity="0.45" stroke-width="1.2" />
            <line x1="720" y1="450" x2="960" y2="40" stroke="#fff4d6" stroke-opacity="0.45" stroke-width="1.2" />
            <circle cx="720" cy="450" r="140" fill="none" stroke="#e8c77b" stroke-opacity="0.32" stroke-width="1.4" stroke-dasharray="10 14" />
            <circle cx="720" cy="450" r="240" fill="none" stroke="#72d5ff" stroke-opacity="0.22" stroke-width="1.1" />
          </g>
        </svg>
      </template>

      <!-- Day Dawn: Diagonal warm sunlight sweep (no harsh white flash) -->
      <template v-else-if="fx.activeCinematic.value.kind === 'day_dawn'">
        <div
          class="absolute inset-0"
          style="background: linear-gradient(180deg, rgba(16,22,40,0.48) 0%, rgba(235,212,172,0.28) 100%)"
        />
        <div
          class="absolute inset-y-0 w-[44%]"
          style="
            background: linear-gradient(90deg, transparent 0%, rgba(255,243,210,0.48) 50%, transparent 100%);
            animation: hsrDawnSweep 720ms cubic-bezier(0.22, 1, 0.36, 1) forwards;
          "
        />
      </template>

      <!-- PK Duel: Opposing astral ticket ribbons -->
      <template v-else-if="fx.activeCinematic.value.kind === 'pk_duel'">
        <div class="absolute inset-0 bg-black/52" />
        <div
          class="absolute left-0 top-1/2 -translate-y-1/2 w-[50%] h-24 bg-gradient-to-r from-[#233256]/90 to-[#233256]/20 border-y border-[#72d5ff]/55"
          style="animation: hsrPkLeft 580ms cubic-bezier(0.22, 1, 0.36, 1) forwards"
        />
        <div
          class="absolute right-0 top-1/2 -translate-y-1/2 w-[50%] h-24 bg-gradient-to-l from-[#3a1922]/90 to-[#3a1922]/20 border-y border-[#ef6f7a]/55"
          style="animation: hsrPkRight 580ms cubic-bezier(0.22, 1, 0.36, 1) forwards"
        />
      </template>

      <!-- Game Victory -->
      <template v-else>
        <div
          class="absolute inset-0"
          :style="{
            background:
              fx.activeCinematic.value.tone === 'emerald'
                ? 'radial-gradient(circle at 50% 48%, rgba(26,72,58,0.72) 0%, rgba(7,12,20,0.9) 80%)'
                : 'radial-gradient(circle at 50% 48%, rgba(88,24,36,0.74) 0%, rgba(10,7,14,0.92) 80%)',
          }"
        />
      </template>

      <!-- Center Title -->
      <div
        class="relative z-10 text-center px-6 space-y-2 pointer-events-none"
        :style="{ animation: `hsrTitleFade ${fx.activeCinematic.value.durationMs}ms cubic-bezier(0.22, 1, 0.36, 1) forwards` }"
      >
        <div class="flex items-center justify-center gap-3 text-[#e8c77b]">
          <span class="h-[1px] w-14 bg-gradient-to-r from-transparent to-[#e8c77b]" />
          <span class="text-sm">✦</span>
          <span class="h-[1px] w-14 bg-gradient-to-l from-transparent to-[#e8c77b]" />
        </div>
        <h2 class="font-display text-3xl md:text-4xl font-bold tracking-[0.2em] text-[#f8f3e6] drop-shadow-[0_4px_18px_rgba(0,0,0,0.5)]">
          {{ fx.activeCinematic.value.title }}
        </h2>
        <p class="text-xs md:text-sm tracking-[0.16em] text-[#d5ddec]/90">
          {{ fx.activeCinematic.value.subtitle }}
        </p>
      </div>

      <span class="fixed bottom-6 right-6 text-[11px] tracking-widest text-[#e8c77b]/70 pointer-events-none">
        点击任意处 / Esc 跳过
      </span>
    </div>
  </Teleport>
</template>
