<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { getCharacterStyle } from '../../data/characters'
import type { Expression } from '../../types/game'

const props = defineProps<{
  characterId?: string
  expression?: Expression
  size?: 'sm' | 'md' | 'bust'
  isNight?: boolean
}>()

const ch = computed(() => getCharacterStyle(props.characterId))
const expr = computed(() => props.expression ?? 'neutral')
const isBust = computed(() => props.size === 'bust')
const rimColor = computed(() => (props.isNight ? '#e8c77b' : '#b0812d'))
const irisGradId = computed(() => `iris-${ch.value.id}`)
const imgFailed = ref(false)

watch(
  () => props.characterId,
  () => {
    imgFailed.value = false
  }
)
</script>

<template>
  <img
    v-if="ch.portraitUrl && !imgFailed"
    :src="ch.portraitUrl"
    :alt="ch.name"
    draggable="false"
    class="w-full h-full object-cover object-[50%_18%] block select-none transition-transform duration-300"
    :class="expr === 'surprised' ? 'scale-[1.05]' : (expr === 'serious' ? 'scale-[1.03]' : (expr === 'thinking' ? 'scale-[1.01]' : 'scale-100'))"
    @error="imgFailed = true"
  />
  <svg
    v-else
    :viewBox="isBust ? '0 0 220 260' : '0 0 120 120'"
    class="w-full h-full block"
    aria-hidden="true"
  >
    <defs>
      <linearGradient :id="irisGradId" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" :stop-color="ch.hairShade" />
        <stop offset="55%" :stop-color="ch.eyes" />
        <stop offset="100%" :stop-color="rimColor" stop-opacity="0.92" />
      </linearGradient>
    </defs>
    <g :transform="isBust ? 'translate(10, 8) scale(1.66)' : 'translate(0, 0)'">
      <!-- Astral Express Brass Astrolabe Halo behind Bust -->
      <g v-if="isBust">
        <circle cx="60" cy="56" r="40" :fill="rimColor" fill-opacity="0.08" />
        <circle cx="60" cy="56" r="44" fill="none" :stroke="rimColor" stroke-opacity="0.32" stroke-width="0.9" stroke-dasharray="3 5" />
      </g>

      <!-- Back Hair -->
      <path
        v-if="ch.hairStyle === 'long'"
        d="M27 50 Q23 99 33 119 L87 119 Q97 99 93 50 Q90 15 60 15 Q30 15 27 50 Z"
        :fill="ch.hairShade"
      />
      <path
        v-else-if="ch.hairStyle === 'twintail'"
        d="M28 42 Q12 68 18 112 L34 108 Q30 74 36 52 Z M92 42 Q108 68 102 112 L86 108 Q90 74 84 52 Z"
        :fill="ch.hairShade"
      />
      <path
        v-else-if="ch.hairStyle === 'bob'"
        d="M28 48 Q25 84 36 96 L84 96 Q95 84 92 48 Q88 18 60 18 Q32 18 28 48 Z"
        :fill="ch.hairShade"
      />
      <path
        v-else-if="ch.hairStyle === 'side'"
        d="M30 46 Q25 88 32 114 L51 110 Q42 82 40 50 Z M89 46 Q92 84 85 100 L78 96 Q82 70 84 48 Z"
        :fill="ch.hairShade"
      />
      <path
        v-else
        d="M31 48 Q30 76 38 86 L82 86 Q90 76 89 48 Q86 19 60 19 Q34 19 31 48 Z"
        :fill="ch.hairShade"
      />

      <!-- Academy Uniform Shoulders & Bust -->
      <path
        d="M18 120 Q27 95 47 90 L73 90 Q93 95 102 120 Z"
        :fill="ch.outfit"
      />
      <!-- Rim Light Shoulder Highlight -->
      <path
        d="M22 116 Q30 96 47 91 M98 116 Q90 96 73 91"
        fill="none"
        :stroke="rimColor"
        stroke-opacity="0.32"
        stroke-width="1.4"
      />
      <!-- Shirt Collar & Shadow -->
      <path d="M47 90 L60 110 L73 90 Z" fill="#f3f1ea" fill-opacity="0.94" />
      <path d="M44 90 L53 102 L47 104 L40 94 Z M76 90 L67 102 L73 104 L80 94 Z" :fill="ch.outfit" stroke="rgba(255,255,255,0.12)" stroke-width="0.6" />
      <path
        v-if="ch.accessory === 'ribbon'"
        d="M52 98 L60 103 L68 98 L66 108 L60 104 L54 108 Z"
        :fill="ch.accent"
      />
      <path
        v-else-if="ch.accessory === 'scarf'"
        d="M42 91 Q60 104 78 91 L76 105 Q60 114 44 105 Z"
        :fill="ch.accent"
        fill-opacity="0.86"
      />
      <path
        v-else-if="ch.accessory === 'collar'"
        d="M45 92 L56 103 L60 98 L64 103 L75 92"
        fill="none"
        :stroke="ch.accent"
        stroke-width="2"
      />

      <!-- Astral Express Brass Lapel Pin -->
      <polygon
        points="43,103 45.2,100.8 47.4,103 45.2,105.2"
        fill="#e8c77b"
        fill-opacity="0.92"
      />
      <!-- Neck & Chin Shadow -->
      <rect x="53" y="80" width="14" height="15" rx="4" fill="#efd9cc" />
      <path d="M53 82 Q60 88 67 82 L67 85 Q60 90 53 85 Z" fill="#d9b6a3" fill-opacity="0.55" />

      <!-- Face -->
      <path
        d="M38 52 Q38 81 60 85 Q82 81 82 52 Q82 28 60 28 Q38 28 38 52 Z"
        fill="#f8e8de"
      />
      <!-- Soft Cheek Blush -->
      <ellipse cx="47" cy="67" rx="4.8" ry="2.2" fill="#e6a0a0" fill-opacity="0.28" />
      <ellipse cx="73" cy="67" rx="4.8" ry="2.2" fill="#e6a0a0" fill-opacity="0.28" />

      <!-- Eyes -->
      <g v-if="expr === 'thinking'">
        <path d="M44 56.5 Q49 53.5 54 56.5" fill="none" stroke="#2c303a" stroke-width="2" stroke-linecap="round" />
        <path d="M66 56.5 Q71 53.5 76 56.5" fill="none" stroke="#2c303a" stroke-width="2" stroke-linecap="round" />
        <circle cx="50.5" cy="61" r="2.9" :fill="`url(#${irisGradId})`" />
        <circle cx="72.5" cy="61" r="2.9" :fill="`url(#${irisGradId})`" />
        <circle cx="51.4" cy="59.8" r="1" fill="#ffffff" />
        <circle cx="73.4" cy="59.8" r="1" fill="#ffffff" />
      </g>
      <g v-else-if="expr === 'surprised'">
        <ellipse cx="49" cy="59" rx="4.9" ry="5.7" fill="#ffffff" />
        <ellipse cx="71" cy="59" rx="4.9" ry="5.7" fill="#ffffff" />
        <circle cx="49" cy="59" r="3.5" :fill="`url(#${irisGradId})`" />
        <circle cx="71" cy="59" r="3.5" :fill="`url(#${irisGradId})`" />
        <circle cx="50.3" cy="57.2" r="1.3" fill="#ffffff" />
        <circle cx="72.3" cy="57.2" r="1.3" fill="#ffffff" />
        <path d="M44 51.5 Q49 49.5 54 51.5 M66 51.5 Q71 49.5 76 51.5" fill="none" stroke="#2f333f" stroke-width="1.4" stroke-linecap="round" />
      </g>
      <g v-else>
        <ellipse cx="49" cy="59.5" rx="4.5" ry="4.9" fill="#ffffff" />
        <ellipse cx="71" cy="59.5" rx="4.5" ry="4.9" fill="#ffffff" />
        <ellipse cx="49" cy="60" rx="3.2" ry="3.6" :fill="`url(#${irisGradId})`" />
        <ellipse cx="71" cy="60" rx="3.2" ry="3.6" :fill="`url(#${irisGradId})`" />
        <circle cx="49" cy="60.4" r="1.4" fill="#1e2430" fill-opacity="0.7" />
        <circle cx="71" cy="60.4" r="1.4" fill="#1e2430" fill-opacity="0.7" />
        <circle cx="50.4" cy="58.4" r="1.2" fill="#ffffff" />
        <circle cx="72.4" cy="58.4" r="1.2" fill="#ffffff" />
        <!-- HSR 4-point star iris catchlight -->
        <path d="M47.8 60.8 Q48 61.9 49.1 62.1 Q48 62.3 47.8 63.4 Q47.6 62.3 46.5 62.1 Q47.6 61.9 47.8 60.8 Z" fill="#fff4d6" />
        <path d="M69.8 60.8 Q70 61.9 71.1 62.1 Q70 62.3 69.8 63.4 Q69.6 62.3 68.5 62.1 Q69.6 61.9 69.8 60.8 Z" fill="#fff4d6" />
        <path d="M43.5 55 Q49 52.8 54.5 55 M65.5 55 Q71 52.8 76.5 55" fill="none" stroke="#2f333f" stroke-width="1.65" stroke-linecap="round" />
      </g>

      <!-- Glasses Accessory -->
      <g v-if="ch.accessory === 'glasses'" fill="none" :stroke="ch.accent" stroke-width="1.4" stroke-opacity="0.92">
        <rect x="42" y="54" width="14" height="10" rx="3" />
        <rect x="64" y="54" width="14" height="10" rx="3" />
        <line x1="56" y1="59" x2="64" y2="59" />
      </g>

      <!-- Mouth -->
      <path
        v-if="expr === 'surprised'"
        d="M57.5 74.5 Q60 78.5 62.5 74.5 Q60 72 57.5 74.5 Z"
        fill="#a36c6f"
      />
      <path
        v-else-if="expr === 'thinking'"
        d="M56.5 74.5 L63 73.5"
        fill="none"
        stroke="#8d6262"
        stroke-width="1.6"
        stroke-linecap="round"
      />
      <path
        v-else
        d="M56 73.5 Q60 76.4 64 73.5"
        fill="none"
        stroke="#8d6262"
        stroke-width="1.5"
        stroke-linecap="round"
      />

      <!-- Front Hair Bangs & Layered Anime Specular Sheen -->
      <path
        d="M32 52 Q32 22 60 21 Q88 22 88 52 Q83 39 76 51 Q70 36 62 50 Q55 37 48 51 Q41 38 32 52 Z"
        :fill="ch.hair"
      />
      <path
        d="M40 37 Q60 28 80 37"
        fill="none"
        :stroke="rimColor"
        stroke-opacity="0.34"
        stroke-width="2.2"
        stroke-linecap="round"
      />
      <path
        d="M44 41 Q60 35 76 41"
        fill="none"
        stroke="#ffffff"
        stroke-opacity="0.24"
        stroke-width="1.2"
        stroke-linecap="round"
      />

      <!-- Hair Clip -->
      <rect
        v-if="ch.accessory === 'clip'"
        x="71"
        y="36"
        width="10"
        height="3.2"
        rx="1.5"
        transform="rotate(18 76 38)"
        :fill="ch.accent"
      />
    </g>
  </svg>
</template>
