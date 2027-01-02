<script setup lang="ts">
import { computed } from 'vue'
import { useGameFX } from '../../composables/useGameFX'
import { getRoleCardMeta } from '../../data/roleCards'

const fx = useGameFX()
const cut = computed(() => fx.activeCutIn.value)
const meta = computed(() => (cut.value ? getRoleCardMeta(cut.value.roleKey) : null))
</script>

<template>
  <Teleport to="body">
    <div
      v-if="cut && meta"
      :key="cut.id"
      class="fixed inset-0 z-[80] pointer-events-none flex items-center justify-center overflow-hidden"
    >
      <!-- Static angled HSR Ultimate Cut-In ribbon (only translateX + opacity animated) -->
      <div
        class="relative w-[112vw] h-[25vh] min-h-[152px] max-h-[218px] overflow-hidden"
        style="
          clip-path: polygon(0 14%, 100% 0%, 100% 86%, 0 100%);
          border-top: 2px solid rgba(232, 199, 123, 0.85);
          border-bottom: 2px solid rgba(232, 199, 123, 0.85);
        "
        :style="{
          background: meta.bgGradient,
          animation: `hsrCutInRibbon ${cut.durationMs}ms cubic-bezier(0.22, 1, 0.36, 1) forwards`,
        }"
      >
        <!-- Cropped character illustration band -->
        <img
          v-if="meta.artUrl"
          :src="meta.artUrl"
          :alt="cut.title"
          class="absolute right-[6%] inset-y-0 h-full w-[58%] object-cover opacity-88"
          :style="{ objectPosition: `center ${meta.artFocusY}` }"
        />
        <!-- Diagonal mask blending portrait into left text region -->
        <div
          class="absolute inset-0"
          :style="{
            background: `linear-gradient(100deg, rgba(8,11,22,0.96) 0%, rgba(8,11,22,0.86) 44%, ${cut.accent}22 76%, rgba(8,11,22,0.68) 100%)`,
          }"
        />
        <!-- Gold accent diagonal slash -->
        <div
          class="absolute inset-y-0 left-[40%] w-[2px] opacity-75"
          :style="{ background: cut.accent, transform: 'rotate(12deg) scaleY(1.6)' }"
        />

        <!-- Skill Typography -->
        <div class="relative z-10 h-full max-w-5xl mx-auto px-10 md:px-16 flex flex-col justify-center gap-1.5">
          <div class="flex items-center gap-2 text-[11px] font-bold tracking-[0.24em]" :style="{ color: cut.accent }">
            <span>✦</span>
            <span>{{ meta.enTitle }}</span>
          </div>
          <div class="font-display text-3xl md:text-5xl font-bold tracking-[0.14em] text-[#f8f3e6] drop-shadow-[0_4px_14px_rgba(0,0,0,0.6)]">
            {{ cut.title }}
          </div>
          <div class="text-xs md:text-sm tracking-[0.12em] text-[#d5ddec]">
            {{ cut.subtitle }}
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>
