<script setup lang="ts">
defineProps<{
  isNight: boolean
}>()
</script>

<template>
  <!-- Z-00 / Z-10: Pure static crossfading Astral Express observation parlor scenes. Zero animated blur orbs = zero compositor flicker! -->
  <div class="fixed inset-0 z-0 pointer-events-none overflow-hidden select-none" aria-hidden="true">
    <!-- Night Layer: Astral Warp / Observation Car -->
    <div
      class="absolute inset-0 transition-opacity duration-[1100ms] ease-in-out"
      :style="{ opacity: isNight ? 1 : 0 }"
    >
      <svg class="w-full h-full" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="hsrNightSky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#070a15" />
            <stop offset="48%" stop-color="#111830" />
            <stop offset="100%" stop-color="#0a0e1b" />
          </linearGradient>
          <radialGradient id="nebulaCyan" cx="32%" cy="28%" r="42%">
            <stop offset="0%" stop-color="#72d5ff" stop-opacity="0.22" />
            <stop offset="55%" stop-color="#2c4e7d" stop-opacity="0.08" />
            <stop offset="100%" stop-color="#070a15" stop-opacity="0" />
          </radialGradient>
          <radialGradient id="nebulaViolet" cx="72%" cy="24%" r="40%">
            <stop offset="0%" stop-color="#8a74e8" stop-opacity="0.20" />
            <stop offset="55%" stop-color="#483688" stop-opacity="0.07" />
            <stop offset="100%" stop-color="#070a15" stop-opacity="0" />
          </radialGradient>
          <radialGradient id="starburstGlow" cx="50%" cy="21%" r="28%">
            <stop offset="0%" stop-color="#fff4d6" stop-opacity="0.34" />
            <stop offset="42%" stop-color="#e8c77b" stop-opacity="0.12" />
            <stop offset="100%" stop-color="#070a15" stop-opacity="0" />
          </radialGradient>
          <linearGradient id="railTrail" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stop-color="#72d5ff" stop-opacity="0" />
            <stop offset="38%" stop-color="#72d5ff" stop-opacity="0.55" />
            <stop offset="62%" stop-color="#e8c77b" stop-opacity="0.72" />
            <stop offset="100%" stop-color="#fff4d6" stop-opacity="0" />
          </linearGradient>
          <linearGradient id="obsTableNight" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#171e35" stop-opacity="0.86" />
            <stop offset="100%" stop-color="#0a0e1b" stop-opacity="0.96" />
          </linearGradient>
        </defs>

        <rect width="1440" height="900" fill="url(#hsrNightSky)" />
        <rect width="1440" height="900" fill="url(#nebulaCyan)" />
        <rect width="1440" height="900" fill="url(#nebulaViolet)" />
        <rect width="1440" height="900" fill="url(#starburstGlow)" />

        <!-- Star Rail Warp Light Tracks -->
        <g fill="none">
          <path d="M-80 490 Q460 220 1520 120" stroke="url(#railTrail)" stroke-width="2.4" opacity="0.7" />
          <path d="M-60 512 Q475 244 1520 144" stroke="url(#railTrail)" stroke-width="1.2" opacity="0.48" />
          <path d="M120 40 Q680 310 1390 420" stroke="rgba(114,213,255,0.20)" stroke-width="1.1" />
        </g>

        <!-- Distant Ringed Planet Silhouette -->
        <g transform="translate(1055 215)">
          <circle cx="0" cy="0" r="46" fill="#182342" stroke="rgba(232,199,123,0.26)" stroke-width="1.2" />
          <ellipse cx="0" cy="0" rx="88" ry="16" fill="none" stroke="rgba(232,199,123,0.34)" stroke-width="2" transform="rotate(-14)" />
          <ellipse cx="0" cy="0" rx="74" ry="12" fill="none" stroke="rgba(114,213,255,0.24)" stroke-width="1" transform="rotate(-14)" />
        </g>

        <!-- Crisp Starfield -->
        <g fill="#f6f2e8">
          <circle cx="240" cy="145" r="1.4" opacity="0.7" />
          <circle cx="388" cy="212" r="1.9" opacity="0.82" />
          <circle cx="510" cy="118" r="1.2" opacity="0.65" />
          <circle cx="622" cy="285" r="1.5" opacity="0.75" />
          <circle cx="812" cy="138" r="1.6" opacity="0.78" />
          <circle cx="940" cy="296" r="1.2" opacity="0.6" />
          <circle cx="1188" cy="160" r="1.8" opacity="0.8" />
          <circle cx="1265" cy="308" r="1.2" opacity="0.58" />
          <circle cx="315" cy="332" r="1.2" opacity="0.6" />
          <circle cx="852" cy="360" r="1.3" opacity="0.66" />
        </g>

        <!-- HSR Signature 4-Point Astral Starburst -->
        <g transform="translate(720 192)">
          <path d="M0,-44 Q3,-6 44,0 Q3,6 0,44 Q-3,6 -44,0 Q-3,-6 0,-44 Z" fill="#fff4d6" fill-opacity="0.92" />
          <circle cx="0" cy="0" r="62" fill="none" stroke="rgba(232,199,123,0.34)" stroke-width="1.2" />
          <circle cx="0" cy="0" r="96" fill="none" stroke="rgba(114,213,255,0.20)" stroke-width="1" stroke-dasharray="4 8" />
        </g>

        <!-- Panoramic Art-Deco Astral Express Observation Window -->
        <g fill="none">
          <path d="M135 610 V275 Q720 18 1305 275 V610" stroke="rgba(232,199,123,0.32)" stroke-width="3" />
          <path d="M175 610 V290 Q720 56 1265 290 V610" stroke="rgba(232,199,123,0.16)" stroke-width="1.2" />
          <!-- Curved brass carriage mullions -->
          <path d="M405 180 V610" stroke="rgba(232,199,123,0.22)" stroke-width="1.6" />
          <path d="M1035 180 V610" stroke="rgba(232,199,123,0.22)" stroke-width="1.6" />
          <path d="M210 430 Q720 355 1230 430" stroke="rgba(232,199,123,0.16)" stroke-width="1.2" />
          <!-- Side obsidian carriage pillars -->
          <rect x="0" y="0" width="128" height="900" fill="rgba(7,10,21,0.58)" />
          <rect x="1312" y="0" width="128" height="900" fill="rgba(7,10,21,0.58)" />
        </g>

        <!-- Foreground Astrolabe Round Table -->
        <ellipse cx="720" cy="616" rx="486" ry="194" fill="url(#obsTableNight)" stroke="rgba(232,199,123,0.38)" stroke-width="1.8" />
        <ellipse cx="720" cy="616" rx="420" ry="164" fill="none" stroke="rgba(232,199,123,0.14)" stroke-width="1" stroke-dasharray="5 9" />
        <ellipse cx="720" cy="616" rx="300" ry="114" fill="none" stroke="rgba(114,213,255,0.16)" stroke-width="1.1" />
        <ellipse cx="720" cy="616" rx="180" ry="68" fill="none" stroke="rgba(232,199,123,0.18)" stroke-width="1" />
        <!-- 4-point compass markers on table inlay -->
        <g fill="rgba(232,199,123,0.45)">
          <polygon points="720,422 724,432 720,442 716,432" />
          <polygon points="720,790 724,800 720,810 716,800" />
          <polygon points="234,616 244,612 254,616 244,620" />
          <polygon points="1186,616 1196,612 1206,616 1196,620" />
        </g>

        <!-- Soft Outer Vignette -->
        <rect width="1440" height="900" fill="none" stroke="rgba(4,6,14,0.52)" stroke-width="150" />
      </svg>
    </div>

    <!-- Day Layer: Sunlit Parlor Car / Golden Hour -->
    <div
      class="absolute inset-0 transition-opacity duration-[1100ms] ease-in-out"
      :style="{ opacity: isNight ? 0 : 1 }"
    >
      <svg class="w-full h-full" viewBox="0 0 1440 900" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id="hsrDaySky" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#f8f3e9" />
            <stop offset="52%" stop-color="#ece2d1" />
            <stop offset="100%" stop-color="#dbd0bc" />
          </linearGradient>
          <radialGradient id="hsrDaySun" cx="50%" cy="20%" r="46%">
            <stop offset="0%" stop-color="#fffef9" stop-opacity="0.96" />
            <stop offset="48%" stop-color="#f5e1b8" stop-opacity="0.42" />
            <stop offset="100%" stop-color="#ece2d1" stop-opacity="0" />
          </radialGradient>
        </defs>

        <rect width="1440" height="900" fill="url(#hsrDaySky)" />
        <rect width="1440" height="900" fill="url(#hsrDaySun)" />

        <!-- Distant Sunlit Star-Trail & Astral Emblem -->
        <path d="M-80 490 Q460 220 1520 120" fill="none" stroke="rgba(176,129,45,0.22)" stroke-width="2" />
        <g transform="translate(720 192)">
          <path d="M0,-38 Q3,-5 38,0 Q3,5 0,38 Q-3,5 -38,0 Q-3,-5 0,-38 Z" fill="#fffdf6" fill-opacity="0.94" stroke="rgba(176,129,45,0.35)" stroke-width="1" />
          <circle cx="0" cy="0" r="62" fill="none" stroke="rgba(176,129,45,0.26)" stroke-width="1.2" />
          <circle cx="0" cy="0" r="96" fill="none" stroke="rgba(34,111,168,0.16)" stroke-width="1" stroke-dasharray="4 8" />
        </g>

        <!-- Sunlit Observation Window Brass Frame -->
        <g fill="none">
          <path d="M135 610 V275 Q720 18 1305 275 V610" stroke="rgba(176,129,45,0.34)" stroke-width="3" />
          <path d="M175 610 V290 Q720 56 1265 290 V610" stroke="rgba(176,129,45,0.18)" stroke-width="1.2" />
          <path d="M405 180 V610" stroke="rgba(176,129,45,0.22)" stroke-width="1.6" />
          <path d="M1035 180 V610" stroke="rgba(176,129,45,0.22)" stroke-width="1.6" />
          <path d="M210 430 Q720 355 1230 430" stroke="rgba(176,129,45,0.18)" stroke-width="1.2" />
          <rect x="0" y="0" width="128" height="900" fill="rgba(166,144,110,0.18)" />
          <rect x="1312" y="0" width="128" height="900" fill="rgba(166,144,110,0.18)" />
        </g>

        <!-- Diagonal Golden Sunlight Shafts -->
        <polygon points="560,80 880,80 1160,900 280,900" fill="rgba(255,251,236,0.26)" />

        <!-- Ivory-Marble & Brass Astrolabe Table -->
        <ellipse cx="720" cy="616" rx="486" ry="194" fill="rgba(255,251,244,0.68)" stroke="rgba(176,129,45,0.36)" stroke-width="1.8" />
        <ellipse cx="720" cy="616" rx="420" ry="164" fill="none" stroke="rgba(176,129,45,0.18)" stroke-width="1" stroke-dasharray="5 9" />
        <ellipse cx="720" cy="616" rx="300" ry="114" fill="none" stroke="rgba(34,111,168,0.16)" stroke-width="1.1" />
        <ellipse cx="720" cy="616" rx="180" ry="68" fill="none" stroke="rgba(176,129,45,0.22)" stroke-width="1" />
      </svg>
    </div>
  </div>
</template>
