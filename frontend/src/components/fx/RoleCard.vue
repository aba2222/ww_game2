<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { getRoleCardMeta } from '../../data/roleCards'
import { useUiStore } from '../../stores/uiStore'

const props = withDefaults(
  defineProps<{
    roleKey: string
    interactive?: boolean
    compact?: boolean
    shineTrigger?: number
  }>(),
  {
    interactive: true,
    compact: false,
    shineTrigger: 0,
  }
)

const ui = useUiStore()
const meta = computed(() => getRoleCardMeta(props.roleKey))
const artFailed = ref(false)
const shineRunKey = ref(0)
const tiltX = ref(0)
const tiltY = ref(0)
const parX = ref(0)
const parY = ref(0)

watch(
  () => props.roleKey,
  () => {
    artFailed.value = false
    shineRunKey.value += 1
  }
)

watch(
  () => props.shineTrigger,
  () => {
    shineRunKey.value += 1
  }
)

onMounted(() => {
  shineRunKey.value += 1
})

function onPointerMove(ev: PointerEvent) {
  if (!props.interactive || ui.lowEffects || ev.pointerType === 'touch') return
  const el = ev.currentTarget as HTMLElement
  const rect = el.getBoundingClientRect()
  const nx = (ev.clientX - rect.left) / rect.width - 0.5
  const ny = (ev.clientY - rect.top) / rect.height - 0.5
  tiltY.value = Number((nx * 14).toFixed(2))
  tiltX.value = Number((-ny * 10).toFixed(2))
  parX.value = Number((-nx * 10).toFixed(2))
  parY.value = Number((-ny * 8).toFixed(2))
}

function onPointerLeave() {
  tiltX.value = 0
  tiltY.value = 0
  parX.value = 0
  parY.value = 0
}

const factionBadgeClass = computed(() => {
  if (meta.value.faction === 'wolf') {
    return 'bg-[#ef6f7a]/22 text-[#ffb3ba] border-[#ef6f7a]/55'
  }
  if (meta.value.faction === 'god') {
    return 'bg-[#72d5ff]/18 text-[#bceaff] border-[#72d5ff]/50'
  }
  return 'bg-[#e8c77b]/22 text-[#f6e1ae] border-[#e8c77b]/55'
})

const hasArt = computed(() => Boolean(meta.value.artUrl) && !artFailed.value)
</script>

<template>
  <!-- Separated 3D tilt wrapper vs overflow-hidden inner clip layer (zero flattening!) -->
  <div
    class="relative select-none"
    :class="compact ? 'w-[220px] aspect-[2/3]' : 'w-[276px] sm:w-[300px] aspect-[2/3]'"
    style="perspective: 1100px"
    @pointermove="onPointerMove"
    @pointerleave="onPointerLeave"
  >
    <div
      class="relative w-full h-full transition-transform duration-200 ease-out"
      :style="{
        transform: `rotateX(${tiltX}deg) rotateY(${tiltY}deg)`,
        transformStyle: 'preserve-3d',
      }"
    >
      <!-- Inner clip layer -->
      <div
        class="relative w-full h-full rounded-[22px] overflow-hidden border"
        :style="{
          background: meta.bgGradient,
          borderColor: `${meta.accent}88`,
          boxShadow: 'inset 0 1px 0 rgba(255,244,214,0.34), 0 22px 52px rgba(3,6,16,0.58)',
        }"
      >
        <!-- Z1: Full-bleed character illustration OR ornate constellation placeholder -->
        <img
          v-if="hasArt"
          :src="meta.artUrl!"
          :alt="meta.cardTitle"
          class="absolute inset-0 w-full h-full object-cover object-top transition-transform duration-200 ease-out pointer-events-none"
          :style="{ transform: `scale(1.07) translate3d(${parX}px, ${parY}px, 0)` }"
          @error="artFailed = true"
        />
        <svg
          v-else
          viewBox="0 0 300 450"
          class="absolute inset-0 w-full h-full pointer-events-none"
          aria-hidden="true"
        >
          <defs>
            <radialGradient :id="`rc-glow-${meta.key}`" cx="50%" cy="38%" r="46%">
              <stop offset="0%" :stop-color="meta.accent" stop-opacity="0.34" />
              <stop offset="60%" :stop-color="meta.accent" stop-opacity="0.08" />
              <stop offset="100%" :stop-color="meta.accent" stop-opacity="0" />
            </radialGradient>
          </defs>
          <rect width="300" height="450" :fill="`url(#rc-glow-${meta.key})`" />
          <g fill="none" :stroke="meta.accent" stroke-opacity="0.28">
            <circle cx="150" cy="176" r="88" stroke-width="1.2" />
            <circle cx="150" cy="176" r="64" stroke-width="0.9" stroke-dasharray="4 7" />
            <ellipse cx="150" cy="176" rx="116" ry="34" transform="rotate(-18 150 176)" stroke-width="1" />
            <line x1="150" y1="68" x2="150" y2="284" stroke-opacity="0.18" />
            <line x1="42" y1="176" x2="258" y2="176" stroke-opacity="0.18" />
          </g>
          <path
            d="M150 116 Q155 170 206 176 Q155 182 150 236 Q145 182 94 176 Q145 170 150 116 Z"
            :fill="meta.accent"
            fill-opacity="0.72"
          />
          <text
            x="150"
            y="296"
            text-anchor="middle"
            :fill="meta.accent"
            fill-opacity="0.55"
            font-size="10"
            letter-spacing="4"
          >
            SAMPLE PENDING
          </text>
        </svg>

        <!-- Z2: Static bottom dark vignette for crisp text readability -->
        <div
          class="absolute inset-x-0 bottom-0 h-[44%] pointer-events-none"
          style="background: linear-gradient(180deg, transparent 0%, rgba(7,10,19,0.72) 48%, rgba(6,9,17,0.96) 100%)"
        />

        <!-- Top vignette + HSR card header -->
        <div
          class="absolute inset-x-0 top-0 px-4 pt-3.5 pb-6 flex items-center justify-between text-[10px] font-bold tracking-[0.22em] pointer-events-none"
          style="background: linear-gradient(180deg, rgba(6,9,18,0.68) 0%, transparent 100%)"
        >
          <span class="text-[#f3e3ba] flex items-center gap-1.5">
            <span :style="{ color: meta.accent }">✦</span> 命途残影
          </span>
          <span class="tabular-nums text-[#f3e3ba]/85">{{ meta.number }}</span>
        </div>

        <!-- Z3: Layered SVG brass Art-Deco frame -->
        <svg viewBox="0 0 300 450" class="absolute inset-0 w-full h-full pointer-events-none" aria-hidden="true">
          <rect
            x="10"
            y="10"
            width="280"
            height="430"
            rx="15"
            fill="none"
            stroke="rgba(232,199,123,0.42)"
            stroke-width="1"
          />
          <g stroke="rgba(232,199,123,0.85)" stroke-width="1.6" fill="none">
            <path d="M10 34 V10 H34" />
            <path d="M266 10 H290 V34" />
            <path d="M10 416 V440 H34" />
            <path d="M266 440 H290 V416" />
          </g>
        </svg>

        <!-- Z2: Card Typography -->
        <div class="absolute inset-x-0 bottom-0 px-5 pb-4 pt-2 text-center pointer-events-none space-y-1.5">
          <div class="flex items-center justify-center gap-2">
            <span class="h-[1px] w-8 bg-gradient-to-r from-transparent to-[#e8c77b]/80" />
            <span class="text-[10px]" :style="{ color: meta.accent }">✦</span>
            <span class="h-[1px] w-8 bg-gradient-to-l from-transparent to-[#e8c77b]/80" />
          </div>
          <div class="font-display text-2xl font-bold tracking-[0.14em] text-[#f8f3e6] leading-tight">
            {{ meta.roleName }}
          </div>
          <div class="text-[10px] font-semibold tracking-[0.22em] text-[#e8c77b]/90 uppercase">
            {{ meta.cardTitle }} · {{ meta.enTitle }}
          </div>
          <p v-if="!compact" class="text-[11px] leading-relaxed text-[#cfd6e6]/90 px-1 pt-0.5">
            {{ meta.quote }}
          </p>
          <div class="pt-1 flex items-center justify-center">
            <span
              class="px-2.5 py-0.5 rounded-full text-[10px] font-semibold border tracking-wider"
              :class="factionBadgeClass"
            >
              {{ meta.factionLabel }}
            </span>
          </div>
        </div>

        <!-- Z4: Diagonal holographic shine sweep (pure transform + opacity) -->
        <div
          v-if="!ui.lowEffects"
          :key="`sh-${shineRunKey}`"
          class="absolute -inset-[35%] pointer-events-none"
          style="
            background: linear-gradient(110deg, transparent 38%, rgba(255,244,214,0.28) 49%, rgba(114,213,255,0.16) 54%, transparent 64%);
            animation: hsrShineSweep 920ms cubic-bezier(0.22, 1, 0.36, 1) forwards;
          "
        />
      </div>
    </div>
  </div>
</template>
