<script setup lang="ts">
import { Motion } from 'motion-v'
import { Sun, Volume2, VolumeX, Settings2, LogOut, NotebookPen, Share2, Play, Pause, FastForward, Users, Eye, EyeOff, SlidersHorizontal, BookOpen } from 'lucide-vue-next'
import { computed, onMounted, ref, watch } from 'vue'
import { useGameStore } from './stores/gameStore'
import { useUiStore } from './stores/uiStore'
import StageBackdrop from './components/stage/StageBackdrop.vue'
import RoundTable from './components/stage/RoundTable.vue'
import SpotlightPortrait from './components/stage/SpotlightPortrait.vue'
import PhaseRail from './components/stage/PhaseRail.vue'
import VisualNovelBox from './components/dialogue/VisualNovelBox.vue'
import EvidenceDrawer from './components/sidebar/EvidenceDrawer.vue'
import LobbyLanding from './components/modals/LobbyLanding.vue'
import SeatInspectorModal from './components/modals/SeatInspectorModal.vue'
import RoleRevealOverlay from './components/modals/RoleRevealOverlay.vue'
import GameOverReviewModal from './components/modals/GameOverReviewModal.vue'
import CatchUpPanel from './components/modals/CatchUpPanel.vue'
import SettingsModals from './components/modals/SettingsModals.vue'
import GameFXDirector from './components/fx/GameFXDirector.vue'

const game = useGameStore()
const ui = useUiStore()
const hideMyRole = ref(false)

const showNightScene = computed(() => {
  if (game.isDemoMode && game.demoNightOverride !== null) return game.demoNightOverride
  if (!game.roomCode) return ui.theme === 'eclipse'
  if (game.phase.startsWith('night') || game.phase === 'reveal') return true
  if (game.phase === 'lobby') return ui.theme === 'eclipse'
  return false
})

watch(
  () => ui.drawerOpen,
  (open) => {
    if (open) ui.unreadCount = 0
  }
)

watch(
  () => [game.phase, game.clock.speed] as const,
  ([p, spd]) => {
    ui.syncAudioScene(p, spd)
  },
  { immediate: true }
)

const roleNameMap: Record<string, string> = {
  wolf: '狼人',
  wolf_king: '狼王',
  white_wolf_king: '白狼王',
  wolf_beauty: '狼美人',
  masquerade: '假面',
  seer: '预言家',
  witch: '女巫',
  guard: '守卫',
  hunter: '猎人',
  idiot: '白痴',
  gravekeeper: '守墓人',
  dreamcatcher: '摄梦人',
  dancer: '舞者',
  villager: '村民',
}

const enabledRoleKeys = computed(() =>
  Object.entries(game.config.role_counts || {})
    .filter(([, count]) => count > 0)
    .map(([key]) => key)
)

function onPreferRoleChange(ev: Event) {
  const role = (ev.target as HTMLSelectElement).value
  game.postRoomAction('/prefer-role', { role })
}

function copyInvite() {
  const url = `${location.origin}/?room=${game.roomCode}`
  navigator.clipboard?.writeText(url)
    .then(() => ui.showToast(`已复制邀请链接（房间 ${game.roomCode}）`))
    .catch(() => ui.showToast(`房间号：${game.roomCode}`))
}

onMounted(async () => {
  document.addEventListener('visibilitychange', () => {
    const hidden = document.visibilityState === 'hidden'
    ui.setAudioDucked(hidden)
    if (!hidden && game.roomCode) game.triggerCatchUpIfNeeded()
  })
  await game.fetchMeta()
  await game.fetchRooms()
  const params = new URLSearchParams(window.location.search)
  const room = params.get('room')
  if (room) {
    game.joinRoom(room, false)
  }
})
</script>

<template>
  <div class="relative w-full h-full overflow-hidden">
    <!-- Z-00 / Z-10 Static Crossfading Backdrop -->
    <StageBackdrop :is-night="showNightScene" />

    <!-- Phase Banner (Pure transform/opacity) -->
    <div
      v-if="ui.banner"
      class="fixed top-[68px] left-1/2 -translate-x-1/2 z-50 pointer-events-none"
    >
      <Motion
        :key="ui.banner.title + (ui.banner.subtitle || '')"
        :initial="{ opacity: 0, y: -14 }"
        :animate="{ opacity: 1, y: 0 }"
        :transition="{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }"
        class="ec-glass-strong rounded-full px-6 py-2.5 text-center"
      >
        <div class="font-display text-sm md:text-base font-bold tracking-wider text-[var(--text-primary)]">
          {{ ui.banner.title }}
        </div>
        <div v-if="ui.banner.subtitle" class="text-[11px] text-[var(--text-secondary)]">
          {{ ui.banner.subtitle }}
        </div>
      </Motion>
    </div>

    <!-- Landing Screen -->
    <LobbyLanding v-if="!game.roomCode" />

    <!-- Active Tabletop Stage -->
    <div v-else class="relative z-10 flex flex-col w-full h-full">
      <!-- Top Minimal Context Bar (56px) -->
      <header class="h-14 shrink-0 px-3 md:px-5 flex items-center justify-between gap-2 z-30">
        <div class="ec-glass rounded-full h-10 px-3.5 flex items-center gap-2.5 min-w-0">
          <svg v-if="game.isNightPhase" class="w-4 h-4 text-[var(--accent-gold)] shrink-0" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
            <path d="M12 2 Q13.2 10.8 22 12 Q13.2 13.2 12 22 Q10.8 13.2 2 12 Q10.8 10.8 12 2 Z" />
          </svg>
          <Sun v-else class="w-4 h-4 text-[var(--accent-gold)] shrink-0" />
          <span class="font-display text-sm font-bold tracking-wider shrink-0">星穹议会</span>
          <span class="hidden sm:inline px-1.5 py-0.5 rounded text-[9px] font-bold tracking-[0.16em] bg-[var(--accent-gold-soft)] text-[var(--accent-gold)] border border-[var(--accent-gold)]/30">ASTRAL</span>
          <span class="text-[var(--glass-border-strong)]">|</span>
          <span class="text-xs font-medium truncate text-[var(--text-secondary)]">
            {{ game.day ? `第 ${game.day} 天 · ` : '' }}{{ game.phaseLabel }}
          </span>
          <span class="hidden sm:inline-flex items-center gap-1 text-[11px] tabular-nums text-[var(--text-muted)] shrink-0">
            <Users class="w-3 h-3" /> {{ game.aliveCount }}/{{ game.seats.length }}
          </span>
        </div>

        <div class="flex items-center gap-1.5 shrink-0">
          <!-- WebSocket Reconnect Pill -->
          <button
            v-if="!game.connected && !game.isDemoMode && game.roomCode"
            type="button"
            class="ec-glass rounded-full h-10 px-3 flex items-center text-[11px] font-semibold cursor-pointer"
            :class="game.reconnecting ? 'text-[var(--accent-gold)]' : 'text-[var(--accent-crimson)]'"
            @click="game.retryReconnect()"
          >
            {{ game.reconnecting ? `重连中 (${game.reconnectAttempt}/5)` : '已断开 · 重连' }}
          </button>

          <!-- Countdown Pill -->
          <div
            v-if="game.remainingSeconds > 0"
            class="ec-glass rounded-full h-10 px-3 flex items-center text-xs font-bold tabular-nums"
            :class="game.remainingSeconds <= 8 ? 'text-[var(--accent-crimson)]' : 'text-[var(--text-primary)]'"
          >
            {{ String(game.remainingSeconds).padStart(2, '0') }}s
          </div>

          <!-- My Role Quick Chip (click label to inspect 3D Light-Cone Card, click eye to mask) -->
          <div
            v-if="game.myRole"
            class="hidden sm:flex ec-glass rounded-full h-10 pl-3 pr-1.5 items-center gap-1.5 text-xs font-semibold"
          >
            <button
              type="button"
              class="cursor-pointer hover:text-[var(--accent-gold)] transition-colors"
              title="查看命途光锥底牌"
              @click="ui.previewRoleKey = null; ui.roleCardViewerOpen = true"
            >
              {{ hideMyRole ? '底牌' : game.myRole.name }}
            </button>
            <button
              type="button"
              class="w-6 h-6 rounded-full grid place-items-center hover:bg-[var(--glass-surface-subtle)] cursor-pointer"
              title="隐藏/显示底牌文字"
              @click="hideMyRole = !hideMyRole"
            >
              <EyeOff v-if="hideMyRole" class="w-3.5 h-3.5 text-[var(--text-muted)]" />
              <Eye v-else class="w-3.5 h-3.5 text-[var(--accent-gold)]" />
            </button>
          </div>

          <button
            type="button"
            class="ec-glass rounded-full h-10 px-3 flex items-center gap-1 text-xs font-semibold cursor-pointer"
            @click="copyInvite"
            title="复制邀请链接"
          >
            <Share2 class="w-3.5 h-3.5" />
            <span class="hidden sm:inline">{{ game.roomCode }}</span>
          </button>

          <button
            type="button"
            class="relative ec-glass rounded-full w-10 h-10 grid place-items-center cursor-pointer"
            @click="ui.drawerOpen = !ui.drawerOpen"
            title="议会档案与笔记"
          >
            <NotebookPen class="w-4 h-4" />
            <span
              v-if="ui.unreadCount > 0 && !ui.drawerOpen"
              class="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-[var(--accent-crimson)] text-white text-[10px] font-bold tabular-nums grid place-items-center"
            >
              {{ ui.unreadCount > 99 ? '99+' : ui.unreadCount }}
            </span>
          </button>

          <button
            type="button"
            class="ec-glass rounded-full w-10 h-10 grid place-items-center cursor-pointer"
            @click="ui.guideOpen = true"
            title="规则与术语速查"
          >
            <BookOpen class="w-4 h-4" />
          </button>

          <button
            type="button"
            class="ec-glass rounded-full w-10 h-10 grid place-items-center cursor-pointer"
            @click="ui.toggleSound()"
            title="音效开关"
          >
            <Volume2 v-if="ui.soundEnabled" class="w-4 h-4" />
            <VolumeX v-else class="w-4 h-4 text-[var(--text-muted)]" />
          </button>

          <button
            type="button"
            class="ec-glass rounded-full w-10 h-10 grid place-items-center cursor-pointer"
            @click="ui.settingsOpen = true"
            title="外观与渲染设置"
          >
            <Settings2 class="w-4 h-4" />
          </button>

          <button
            type="button"
            class="ec-glass rounded-full w-10 h-10 grid place-items-center cursor-pointer"
            @click="game.leaveRoom()"
            title="返回大厅"
          >
            <LogOut class="w-4 h-4" />
          </button>
        </div>
      </header>

      <!-- Solo / Spectator Rhythm Control Pill -->
      <div
        v-if="game.clock.can_control_clock && game.phase !== 'lobby' && game.phase !== 'game_over' && !game.isDemoMode"
        class="relative z-30 flex items-center justify-center px-3 pt-1"
        :class="ui.drawerOpen ? 'lg:pr-[336px]' : ''"
      >
        <div class="ec-glass-strong rounded-full px-3 py-1 flex items-center gap-1.5 text-[11px] flex-wrap justify-center">
          <button
            type="button"
            class="px-2.5 py-0.5 rounded-full border border-[var(--glass-border)] cursor-pointer flex items-center gap-1 hover:bg-[var(--glass-surface-subtle)]"
            @click="game.sendClockControl(game.clock.paused ? 'resume' : 'pause')"
          >
            <Play v-if="game.clock.paused" class="w-3 h-3 text-[var(--accent-emerald)]" />
            <Pause v-else class="w-3 h-3 text-[var(--accent-gold)]" />
            <span>{{ game.clock.paused ? '继续' : '暂停' }}</span>
          </button>
          <button
            v-for="spd in [1, 2, 4, 8]"
            :key="`spd-${spd}`"
            type="button"
            class="px-2 py-0.5 rounded-full border cursor-pointer tabular-nums"
            :class="game.clock.speed === spd ? 'bg-[var(--accent-ice)] text-[#101522] border-transparent font-bold' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
            @click="game.sendClockControl('speed', spd)"
          >
            {{ spd === 8 ? '极速' : `${spd}x` }}
          </button>
          <button
            v-if="!game.isSpectator && game.seats.find((s) => s.seat_id === game.mySeatId)?.alive"
            type="button"
            class="px-2.5 py-0.5 rounded-full border cursor-pointer flex items-center gap-1"
            :class="game.clock.skip_to_human_turn ? 'bg-[var(--accent-gold)] text-[#101522] border-transparent font-semibold' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
            @click="game.sendClockControl('skip_to_human_turn', !game.clock.skip_to_human_turn)"
          >
            <FastForward class="w-3 h-3" /> 跳到我的行动
          </button>
          <button
            v-if="game.clock.can_toggle_god_view"
            type="button"
            class="px-2.5 py-0.5 rounded-full border cursor-pointer flex items-center gap-1"
            :class="game.clock.god_view_enabled ? 'bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)] border-[var(--accent-crimson)]/40 font-semibold' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
            @click="game.sendClockControl('toggle_god_view')"
          >
            <Eye v-if="game.clock.god_view_enabled" class="w-3 h-3" />
            <EyeOff v-else class="w-3 h-3" />
            {{ game.clock.god_view_enabled ? '上帝视角' : '原视角' }}
          </button>
        </div>
      </div>

      <!-- Offline Theater Demo Controls Pill -->
      <div
        v-if="game.isDemoMode && game.phase !== 'lobby'"
        class="relative z-30 flex items-center justify-center px-3 pt-1"
        :class="ui.drawerOpen ? 'lg:pr-[336px]' : ''"
      >
        <div class="ec-glass-strong rounded-full px-3.5 py-1 flex items-center gap-1.5 text-[11px] flex-wrap justify-center">
          <span class="text-[var(--accent-gold)] font-semibold px-1">演示剧场</span>
          <button type="button" class="px-2.5 py-0.5 rounded-full border border-[var(--glass-border)] cursor-pointer hover:bg-[var(--glass-surface-subtle)]" @click="game.toggleDemoNight()">切换昼夜</button>
          <button type="button" class="px-2.5 py-0.5 rounded-full border border-[var(--glass-border)] cursor-pointer hover:bg-[var(--glass-surface-subtle)]" @click="game.triggerDemoFlip()">预览翻牌</button>
          <button type="button" class="px-2.5 py-0.5 rounded-full border border-[var(--glass-border)] cursor-pointer hover:bg-[var(--glass-surface-subtle)]" @click="game.pushDemoVote()">模拟票型</button>
          <button type="button" class="px-2.5 py-0.5 rounded-full border border-[var(--glass-border)] cursor-pointer hover:bg-[var(--glass-surface-subtle)]" @click="game.triggerDemoReview()">终局复盘</button>
          <button type="button" class="px-2.5 py-0.5 rounded-full border border-[var(--accent-gold)]/55 text-[var(--accent-gold)] cursor-pointer hover:bg-[var(--accent-gold-soft)]" @click="game.previewSampleCard('seer')">全14张身份卡</button>
          <button type="button" class="px-2.5 py-0.5 rounded-full border border-[var(--accent-crimson)]/55 text-[var(--accent-crimson)] cursor-pointer hover:bg-[var(--accent-crimson-soft)]" @click="game.previewDemoCutIn()">技能Cut-In</button>
          <button type="button" class="px-2.5 py-0.5 rounded-full border border-[var(--accent-ice)]/55 text-[var(--accent-ice)] cursor-pointer hover:bg-[var(--accent-ice-soft)]" @click="game.previewDemoWarp()">星海跃迁</button>
        </div>
      </div>

      <!-- Host Pre-Game Action Strip -->
      <div
        v-if="game.phase === 'lobby'"
        class="relative z-30 flex items-center justify-center px-3 pt-1"
        :class="ui.drawerOpen ? 'lg:pr-[336px]' : ''"
      >
        <div class="ec-glass-strong rounded-full px-4 py-1.5 flex items-center gap-2 flex-wrap justify-center">
          <span class="text-xs text-[var(--text-secondary)]">
            {{ game.config.preset === 'custom' ? `自定义版型 · ${game.config.player_count}人局` : (game.presets[game.config.preset]?.label || `${game.config.player_count}人局`) }}
            · {{ game.config.win_rule === 'side' ? '屠边' : '屠城' }}
          </span>
          <select
            v-if="!game.isSpectator && !game.isDemoMode"
            :value="game.myPreferredRole"
            title="预约本局想体验的角色"
            class="px-2 py-0.5 rounded-full text-[11px] bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-[var(--text-primary)] outline-none cursor-pointer"
            @change="onPreferRoleChange"
          >
            <option value="random">身份：随机</option>
            <option v-for="rk in enabledRoleKeys" :key="`pref-${rk}`" :value="rk">
              想玩：{{ roleNameMap[rk] || rk }}
            </option>
          </select>
          <template v-if="game.isHost">
            <button
              v-for="(_, key) in game.presets"
              :key="`pre-${key}`"
              type="button"
              class="px-2.5 py-0.5 rounded-full text-[11px] font-semibold cursor-pointer"
              :class="game.config.preset === key ? 'bg-[var(--accent-ice)] text-[#101522]' : 'border border-[var(--glass-border)] text-[var(--text-secondary)]'"
              @click="game.postRoomAction('/config', { preset: key, auto_fill_ai: true })"
            >
              {{ key.replace('_', ' ').toUpperCase() }}
            </button>
            <button
              type="button"
              class="px-2.5 py-0.5 rounded-full text-[11px] border border-[var(--glass-border)] text-[var(--text-secondary)] cursor-pointer flex items-center gap-1"
              @click="ui.rulesOpen = true"
            >
              <SlidersHorizontal class="w-3 h-3" /> 规则
            </button>
            <button
              type="button"
              class="px-2.5 py-0.5 rounded-full text-[11px] border border-[var(--glass-border)] text-[var(--text-secondary)] cursor-pointer"
              @click="game.postRoomAction('/fill-ai')"
            >
              AI补齐
            </button>
            <button
              type="button"
              class="px-3.5 py-1 rounded-full text-xs font-bold bg-[var(--accent-gold)] text-[#101522] flex items-center gap-1 cursor-pointer"
              @click="game.postRoomAction('/start')"
            >
              <Play class="w-3 h-3" /> 开始对局
            </button>
          </template>
          <span v-else class="text-xs text-[var(--text-muted)]">等待房主开启议会...</span>
        </div>
      </div>

      <!-- Astral Express Phase Route Rail -->
      <PhaseRail />

      <!-- Z-20 Central Round Table + Spotlight Portrait (drawer-aware right padding keeps stage centered & unobstructed) -->
      <main
        class="relative flex-1 min-h-0 flex flex-col justify-between overflow-hidden transition-[padding] duration-250 ease-out"
        :class="ui.drawerOpen ? 'lg:pr-[336px]' : ''"
      >
        <SpotlightPortrait :is-night="showNightScene" />
        <div class="relative flex-1 min-h-0">
          <RoundTable :is-night="showNightScene" />
        </div>

        <!-- Z-30 Bottom Visual Novel Dialogue Stage -->
        <VisualNovelBox />
      </main>

      <!-- Collapsible Evidence & Notebook Drawer -->
      <EvidenceDrawer />
    </div>

    <!-- Z-40 Modals & Overlays -->
    <CatchUpPanel />
    <RoleRevealOverlay />
    <SeatInspectorModal />
    <GameOverReviewModal />
    <SettingsModals />
    <GameFXDirector />

    <!-- Toast -->
    <div
      v-if="ui.toast"
      class="fixed bottom-[178px] left-1/2 -translate-x-1/2 z-[60] ec-glass-strong rounded-full px-4 py-1.5 text-xs font-semibold text-[var(--text-primary)] pointer-events-none"
    >
      {{ ui.toast }}
    </div>
  </div>
</template>
