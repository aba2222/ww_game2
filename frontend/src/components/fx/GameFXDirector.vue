<script setup lang="ts">
import { DialogContent, DialogDescription, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from 'reka-ui'
import { X } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useGameFX } from '../../composables/useGameFX'
import { ALL_CARD_KEYS, getRoleCardMeta, ROLE_CARDS } from '../../data/roleCards'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'
import CinematicOverlay from './CinematicOverlay.vue'
import RoleCard from './RoleCard.vue'
import SkillCutIn from './SkillCutIn.vue'

const game = useGameStore()
const ui = useUiStore()
const fx = useGameFX()
const shineTick = ref(0)

const activeRoleKey = computed(() => {
  if (ui.previewRoleKey && ROLE_CARDS[ui.previewRoleKey]) return ui.previewRoleKey
  return game.myRole?.key || 'seer'
})

const activeMeta = computed(() => getRoleCardMeta(activeRoleKey.value))

const open = computed({
  get: () => ui.roleCardViewerOpen,
  set: (v: boolean) => {
    ui.roleCardViewerOpen = v
    if (!v) ui.previewRoleKey = null
  },
})

function switchSample(key: string) {
  ui.previewRoleKey = key
  shineTick.value += 1
}

function handleKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Escape') {
    if (fx.activeCinematic.value) {
      fx.skipCinematic()
    } else if (ui.roleCardViewerOpen) {
      ui.roleCardViewerOpen = false
      ui.previewRoleKey = null
    }
  }
}

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <CinematicOverlay />
  <SkillCutIn />

  <!-- Interactive 3D Light-Cone Role Card Viewer -->
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-[60] bg-black/68 backdrop-blur-sm" />
      <DialogContent
        class="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[61] outline-none flex flex-col items-center gap-4 max-w-[95vw]"
      >
        <DialogTitle class="sr-only">命途底牌卡面预览</DialogTitle>
        <DialogDescription class="sr-only">悬停移动指针可体验 3D 倾角与全息流光</DialogDescription>

        <!-- Card switcher (shown in Demo mode or when previewing cards) -->
        <div
          v-if="game.isDemoMode || ui.previewRoleKey"
          class="ec-glass-strong rounded-2xl px-2.5 py-1.5 flex flex-wrap items-center justify-center gap-1 text-[11px] max-w-[92vw] md:max-w-[740px]"
        >
          <button
            v-for="sk in ALL_CARD_KEYS"
            :key="`smp-${sk}`"
            type="button"
            class="px-2.5 py-1 rounded-full font-semibold cursor-pointer transition-colors"
            :class="
              activeRoleKey === sk
                ? 'hsr-btn-gold'
                : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
            "
            @click="switchSample(sk)"
          >
            {{ ROLE_CARDS[sk].roleName }}
          </button>
        </div>

        <RoleCard :role-key="activeRoleKey" :interactive="true" :shine-trigger="shineTick" />

        <div class="ec-glass-strong rounded-2xl px-4 py-2.5 max-w-[340px] text-center space-y-1">
          <div class="text-xs font-semibold text-[var(--accent-gold)]">
            {{ activeMeta.roleName }} · {{ activeMeta.factionLabel }}
          </div>
          <p v-if="!ui.previewRoleKey && game.myRole?.tip" class="text-[11px] leading-relaxed text-[var(--text-secondary)]">
            {{ game.myRole.tip }}
          </p>
          <p v-else class="text-[11px] text-[var(--text-muted)]">
            移动指针体验 3D 光锥倾角与全息流光 · 全 12 张星穹命途卡
          </p>
        </div>

        <button
          type="button"
          class="w-9 h-9 rounded-full ec-glass-strong grid place-items-center text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
          @click="open = false"
          title="关闭"
        >
          <X class="w-4 h-4" />
        </button>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>
