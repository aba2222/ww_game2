<script setup lang="ts">
import { Send, Flag, CheckCircle2, Flame, ShieldAlert, AtSign, HeartPulse, Crosshair, X, Bell } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'
import GlassPanel from '../ui/GlassPanel.vue'

const game = useGameStore()
const ui = useUiStore()
const draft = ref('')
const inputRef = ref<HTMLInputElement | null>(null)

watch(
  () => ui.mentionDraft,
  (val) => {
    if (val) {
      draft.value = draft.value + val
      ui.mentionDraft = ''
      inputRef.value?.focus()
    }
  }
)

const activeMsg = computed(() => game.latestDialogue)
const speakerTitle = computed(() => {
  const sid = game.currentSpeaker ?? activeMsg.value?.seat_id ?? null
  if (!sid) return '月蚀议会'
  const s = game.seats.find((item) => item.seat_id === sid)
  return s ? `${String(s.seat_id).padStart(2, '0')} · ${s.name}` : `${sid}号`
})

const speakerSubtitle = computed(() => {
  if (game.currentSpeakerSeat?.character_title) return game.currentSpeakerSeat.character_title
  if (activeMsg.value?.channel === 'wolf') return '狼队暗语'
  return game.phaseLabel
})

const isStreaming = computed(() => Boolean(activeMsg.value?.meta?.streaming))

const noticeText = computed(() => {
  if (game.phase === 'night_guard' && game.guard) {
    return `守卫提示：上晚守护 ${game.guard.last_guard_target ? game.guard.last_guard_target + '号（今晚不可连守）' : '无'}`
  }
  if (game.phase === 'night_dreamcatcher' && game.dreamcatcher) {
    return `摄梦提示：上晚入梦 ${game.dreamcatcher.last_dream_target ? game.dreamcatcher.last_dream_target + '号（连续两晚同目标将梦死）' : '无'}`
  }
  if (game.phase === 'night_gravekeeper' && game.gravekeeper?.verdicts?.length) {
    const v = game.gravekeeper.verdicts[game.gravekeeper.verdicts.length - 1]
    return `守墓密报：昨日放逐 ${v.seat_id}号 ${v.name} 属于${v.is_wolf ? '狼人阵营' : '好人阵营'}`
  }
  if (game.phase === 'night_wolf_beauty' && game.wolfBeauty) {
    return `狼美人提示：请选择一名非狼玩家魅惑（你不可自爆）`
  }
  if (game.phase === 'night_dancer' && game.dancer) {
    return `舞者提示：选择 3 名未共舞玩家入舞池（已共舞：${game.dancer.danced_seats.length ? game.dancer.danced_seats.join('、') + '号' : '无'}）`
  }
  if (game.phase === 'night_masquerade_check' && game.masquerade) {
    return `假面提示：选择 1 名存活玩家探查其是否在今晚舞池中（免疫女巫毒药）`
  }
  if (game.phase === 'night_masquerade_mask' && game.masquerade) {
    return `假面提示：可为 1 人戴上面具反转其舞池结算阵营（上晚：${game.masquerade.last_mask_target ? game.masquerade.last_mask_target + '号' : '无'}，不可连戴）`
  }
  if (game.phase === 'night_witch' && game.witch && game.permissions.action_purpose === 'night_witch_save' && game.witch.wolf_victim) {
    return `女巫密报：今晚 ${game.witch.wolf_victim}号 中刀，是否使用解药？`
  }
  if (game.latestNotice) {
    return game.latestNotice.text
  }
  return ''
})

const noticeToneClass = computed(() => {
  const kind = game.latestNotice?.kind
  if (
    kind === 'private' ||
    game.phase === 'night_guard' ||
    game.phase === 'night_witch' ||
    game.phase === 'night_dreamcatcher' ||
    game.phase === 'night_gravekeeper' ||
    game.phase === 'night_wolf_beauty' ||
    game.phase === 'night_dancer' ||
    game.phase === 'night_masquerade_check' ||
    game.phase === 'night_masquerade_mask'
  ) {
    return 'text-[var(--accent-gold)]'
  }
  return 'text-[var(--text-secondary)]'
})

const actionVerb = computed(() => {
  const map: Record<string, string> = {
    night_dreamcatcher: '摄梦',
    night_dancer: '邀入舞池',
    night_masquerade_check: '查验舞池',
    night_masquerade_mask: '赐予面具',
    night_guard: '守护',
    night_wolf: '落刀',
    night_wolf_beauty: '魅惑',
    night_witch_save: '解药救人',
    night_witch_poison: '使用毒药',
    night_seer: '查验阵营',
    night_gravekeeper: '确认验尸',
    sheriff_vote: '投警徽票',
    sheriff_pk_vote: '警徽PK投票',
    sheriff_order: '选择发言顺序',
    day_vote: '放逐投票',
    day_pk_vote: 'PK复投',
    shoot: '开枪带走',
    sheriff_transfer: '移交警徽',
  }
  return map[game.permissions.action_purpose] ?? '确认目标'
})

const skipLabel = computed(() => {
  const map: Record<string, string> = {
    night_dreamcatcher: '今晚不摄',
    night_masquerade_check: '跳过查验',
    night_masquerade_mask: '不戴面具',
    night_guard: '今晚空守',
    night_wolf: '放弃落刀',
    night_wolf_beauty: '放弃魅惑',
    night_witch_save: '不用解药',
    night_witch_poison: '不用毒药',
    night_seer: '放弃查验',
    night_gravekeeper: '确认已知',
    sheriff_vote: '弃权',
    sheriff_pk_vote: '弃权',
    day_vote: '弃权',
    day_pk_vote: '弃权',
    shoot: '不开枪',
    sheriff_transfer: '撕毁警徽',
  }
  return map[game.permissions.action_purpose] ?? '跳过'
})

const isSheriffOrder = computed(
  () => game.phase === 'sheriff_order' && game.permissions.can_act && game.permissions.action_purpose === 'sheriff_order'
)

const canQuickWitchSave = computed(
  () =>
    game.phase === 'night_witch' &&
    game.permissions.can_act &&
    game.permissions.action_purpose === 'night_witch_save' &&
    Boolean(game.witch?.wolf_victim)
)

const votePct = computed(() => {
  if (!game.voteProgress.total) return 0
  return Math.min(100, Math.round((game.voteProgress.completed / game.voteProgress.total) * 100))
})

const inputPlaceholder = computed(() => {
  if (game.phase === 'lobby') return '在议会大厅自由交流，按 Enter 发送...'
  if (game.phase === 'night_wolf' && game.permissions.can_speak) return '狼队夜间密聊（仅狼人可见）...'
  if (game.permissions.can_speak) return '轮到你陈述，输入推理内容按 Enter 发送...'
  if (game.currentSpeaker) return `正在聆听 ${game.currentSpeaker}号 发言...`
  return '当前阶段静默聆听或点击圆桌座位执行操作'
})

const aliveOthers = computed(() =>
  game.seats.filter((s) => s.alive && s.seat_id !== game.mySeatId).slice(0, 6)
)

const wolfPlanSummary = computed(() => {
  const entries = Object.entries(game.wolfPlans).filter(([, t]) => t !== null)
  if (!entries.length) return ''
  return entries.map(([w, t]) => `${w}号→${t}号`).join(' · ')
})

function sendChat() {
  const text = draft.value.trim()
  if (!text || !game.permissions.can_speak) return
  const q = game.quoteTarget
  if (game.isDemoMode) {
    game.messages.push({
      id: Date.now(),
      kind: 'chat',
      text,
      seat_id: game.mySeatId,
      sender_name: game.seats.find((s) => s.seat_id === game.mySeatId)?.name ?? '你',
      channel: 'public',
      meta: q ? { quote: { msg_id: q.id, day: q.day, seat_id: q.seat_id, sender_name: q.sender_name, excerpt: q.text.slice(0, 80) } } : {},
      day: game.day,
      phase: game.phase,
      ts: Date.now(),
    })
    draft.value = ''
    game.setQuoteTarget(null)
    return
  }
  game.sendWs({ type: 'chat', text, ...(q ? { quote_msg_id: q.id } : {}) })
  draft.value = ''
  game.setQuoteTarget(null)
}

function submitAction(target: number | null) {
  ui.pendingTarget = null
  game.sendWs({ type: 'action', target })
  ui.showToast(target === null ? '已提交：跳过 / 弃权' : `已提交目标：${target}号`)
}

function submitDancePool() {
  if (ui.pendingDanceTargets.length !== 3) {
    ui.showToast('请先在圆桌选择 3 名玩家')
    return
  }
  const targets = [...ui.pendingDanceTargets]
  ui.pendingDanceTargets = []
  game.sendWs({ type: 'action', targets })
  ui.showToast(`已开启舞池：${targets.map((id) => `${id}号`).join('、')}`)
}

function syncWolfPlan(target: number) {
  game.sendWs({ type: 'wolf_plan', target })
  ui.showToast(`已向狼队友同步拟刀：${target}号`)
}

function insertMention(seatId: number) {
  draft.value += `@${seatId}号 `
  inputRef.value?.focus()
}
</script>

<template>
  <div class="w-full max-w-4xl mx-auto px-3 md:px-5 pb-3 md:pb-4 z-30 pointer-events-auto">
    <!-- Dismissible Floating Vote Tally Card -->
    <div
      v-if="game.activeVoteBallot"
      class="mb-2 ec-glass-strong rounded-2xl px-4 py-2.5 border border-[var(--accent-gold)]/45"
    >
      <div class="flex items-center justify-between gap-2 mb-1">
        <span class="text-xs font-bold text-[var(--accent-gold)]">
          {{ game.activeVoteBallot.meta?.title || '投票结果' }}
        </span>
        <button
          type="button"
          class="w-5 h-5 rounded-full grid place-items-center text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
          @click="game.dismissVoteBallot()"
        >
          <X class="w-3.5 h-3.5" />
        </button>
      </div>
      <div class="flex flex-wrap gap-2 text-xs">
        <span
          v-for="row in game.activeVoteBallot.meta?.rows || []"
          :key="`b-${row.target}`"
          class="px-2.5 py-1 rounded-full bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] tabular-nums"
        >
          <strong>{{ row.target }}号</strong>（{{ row.score }}票）← {{ row.voters.join('、') }}
        </span>
        <span
          v-if="game.activeVoteBallot.meta?.abstainers?.length"
          class="px-2.5 py-1 rounded-full text-[var(--text-muted)] bg-[var(--glass-surface-subtle)]"
        >
          弃权：{{ game.activeVoteBallot.meta.abstainers.join('、') }}
        </span>
      </div>
    </div>

    <!-- Active Challenge Duel Banner -->
    <div
      v-if="game.activeChallenge"
      class="mb-2 ec-glass-strong rounded-2xl px-4 py-2.5 border border-[var(--accent-crimson)]/60 flex flex-col gap-1"
    >
      <div class="flex items-center justify-between gap-2 text-xs">
        <span class="font-bold text-[var(--accent-crimson)]">
          议会质询 · {{ game.activeChallenge.challenger_seat }}号 {{ game.activeChallenge.challenger_name }} → {{ game.activeChallenge.target_seat }}号 {{ game.activeChallenge.target_name }}
        </span>
        <span class="text-[10px] text-[var(--text-muted)]">引用 D{{ game.activeChallenge.quote_day }} 发言</span>
      </div>
      <div class="text-xs text-[var(--text-primary)]">「{{ game.activeChallenge.question }}」</div>
      <div class="text-[10px] text-[var(--text-secondary)] truncate border-l-2 border-[var(--accent-gold)] pl-2">
        原话：{{ game.activeChallenge.quote_excerpt }}
      </div>
    </div>

    <!-- Dancer 3-Seat Pool Confirm Bar -->
    <div
      v-if="game.phase === 'night_dancer' && game.permissions.can_act && game.permissions.action_purpose === 'night_dancer'"
      class="mb-2 ec-glass-strong rounded-2xl px-4 py-2 flex items-center justify-between gap-3 border border-[var(--accent-gold)]/65 flex-wrap"
    >
      <div class="text-xs md:text-sm font-medium text-[var(--text-primary)]">
        舞池共舞：已选 <strong class="text-[var(--accent-gold)] tabular-nums">{{ ui.pendingDanceTargets.length }}/3</strong>
        <span v-if="ui.pendingDanceTargets.length" class="ml-2 text-xs text-[var(--accent-ice)]">
          {{ ui.pendingDanceTargets.map((id) => `${id}号`).join('、') }}
        </span>
      </div>
      <div class="flex items-center gap-2">
        <button
          type="button"
          class="px-3 py-1 rounded-full text-xs border border-[var(--glass-border)] text-[var(--text-secondary)] cursor-pointer"
          @click="ui.pendingDanceTargets = []"
        >
          清空
        </button>
        <button
          type="button"
          :disabled="ui.pendingDanceTargets.length !== 3 || game.syncing"
          class="px-3.5 py-1 rounded-full text-xs font-semibold bg-[var(--accent-gold)] text-[#101522] cursor-pointer disabled:opacity-40"
          @click="submitDancePool"
        >
          确认开启舞池
        </button>
      </div>
    </div>

    <!-- Pending Target Confirm Bar -->
    <div
      v-if="ui.pendingTarget !== null"
      class="mb-2 ec-glass-strong rounded-2xl px-4 py-2 flex items-center justify-between gap-3 flex-wrap"
      :class="
        ['night_witch_poison', 'shoot_hunter', 'shoot_wolf_king', 'shoot_white_wolf'].includes(game.permissions.action_purpose)
          ? 'border border-[var(--accent-crimson)]/75'
          : 'border border-[var(--accent-gold)]/50'
      "
    >
      <div class="text-xs md:text-sm font-medium text-[var(--text-primary)]">
        <span
          v-if="['night_witch_poison', 'shoot_hunter', 'shoot_wolf_king', 'shoot_white_wolf'].includes(game.permissions.action_purpose)"
          class="mr-1.5 px-1.5 py-0.5 rounded text-[10px] font-bold bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)]"
        >高危操作</span>
        已锁定 <strong class="text-[var(--accent-gold)]">{{ ui.pendingTarget }}号</strong>（{{ actionVerb }}）
      </div>
      <div class="flex items-center gap-2">
        <button
          v-if="game.phase === 'night_wolf'"
          type="button"
          class="px-3 py-1 rounded-full text-xs border border-[var(--accent-crimson)]/45 text-[var(--accent-crimson)] flex items-center gap-1 cursor-pointer"
          @click="syncWolfPlan(ui.pendingTarget!)"
        >
          <Crosshair class="w-3 h-3" /> 同步拟刀
        </button>
        <button
          type="button"
          class="px-3 py-1 rounded-full text-xs border border-[var(--glass-border)] text-[var(--text-secondary)] hover:bg-[var(--glass-surface-subtle)] cursor-pointer"
          @click="ui.pendingTarget = null"
        >
          取消
        </button>
        <button
          type="button"
          :disabled="game.syncing"
          class="px-3.5 py-1 rounded-full text-xs font-semibold cursor-pointer disabled:opacity-45"
          :class="
            ['night_witch_poison', 'shoot_hunter', 'shoot_wolf_king', 'shoot_white_wolf'].includes(game.permissions.action_purpose)
              ? 'bg-[var(--accent-crimson)] text-white'
              : 'bg-[var(--accent-gold)] text-[#101522]'
          "
          @click="submitAction(ui.pendingTarget)"
        >
          {{
            game.syncing
              ? '同步中...'
              : game.phase === 'night_wolf'
                ? '确认落刀'
                : game.permissions.action_purpose === 'night_witch_poison'
                  ? '确认毒杀'
                  : game.permissions.action_purpose.startsWith('shoot')
                    ? '确认开枪带走'
                    : '确认提交'
          }}
        </button>
      </div>
    </div>

    <GlassPanel strong rounded="rounded-[24px]" class="overflow-hidden">
      <!-- HSR signature champagne-gold top hairline -->
      <div class="hsr-divider" />
      <!-- Compact Judge / Private Notice Strip (ensures critical info is never missed when drawer is closed) -->
      <div
        v-if="noticeText"
        class="px-4 md:px-5 py-1.5 border-b border-[var(--glass-border)]/70 bg-[var(--glass-surface-subtle)] flex items-center justify-between gap-2 text-[11px]"
      >
        <div class="flex items-center gap-1.5 min-w-0 truncate" :class="noticeToneClass">
          <Bell class="w-3 h-3 shrink-0" />
          <span class="truncate">{{ noticeText }}</span>
        </div>
        <button
          v-if="!ui.drawerOpen"
          type="button"
          class="text-[10px] text-[var(--accent-ice)] shrink-0 cursor-pointer hover:underline"
          @click="ui.drawerOpen = true"
        >
          查看档案
        </button>
      </div>

      <!-- Nameplate & Live Vote Progress Strip -->
      <div class="flex items-center justify-between gap-3 px-4 md:px-5 pt-2.5 pb-1">
        <div class="flex items-center gap-2.5 min-w-0">
          <span class="text-[var(--accent-gold)] text-xs shrink-0">✦</span>
          <span class="font-display text-sm md:text-base font-bold tracking-wider text-[var(--text-primary)] truncate">
            {{ speakerTitle }}
          </span>
          <span class="text-[11px] px-2 py-0.5 rounded-full bg-[var(--glass-surface-subtle)] text-[var(--text-muted)] shrink-0">
            {{ speakerSubtitle }}
          </span>
          <span
            v-if="wolfPlanSummary && game.phase === 'night_wolf'"
            class="text-[11px] px-2 py-0.5 rounded-full bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)] shrink-0"
          >
            拟刀：{{ wolfPlanSummary }}
          </span>
        </div>

        <div v-if="game.voteProgress.total > 0" class="flex items-center gap-2 shrink-0">
          <span class="text-[11px] tabular-nums text-[var(--text-secondary)]">
            已提交 {{ game.voteProgress.completed }} / {{ game.voteProgress.total }}
          </span>
          <div class="w-16 h-1.5 rounded-full bg-[var(--glass-surface-subtle)] overflow-hidden">
            <div
              class="h-full rounded-full bg-[var(--accent-gold)] transition-transform duration-300 origin-left"
              :style="{ transform: `scaleX(${votePct / 100})` }"
            />
          </div>
        </div>
      </div>

      <!-- Visual Novel Primary Dialogue Text -->
      <div class="px-4 md:px-5 py-1.5 min-h-[50px] max-h-[82px] overflow-y-auto">
        <div
          v-if="activeMsg?.meta?.quote"
          class="mb-1 text-[11px] px-2 py-0.5 rounded bg-[var(--glass-surface-subtle)] border-l-2 border-[var(--accent-gold)] text-[var(--text-secondary)] truncate"
        >
          引用 D{{ activeMsg.meta.quote.day }} {{ activeMsg.meta.quote.seat_id }}号：「{{ activeMsg.meta.quote.excerpt }}」
        </div>
        <p v-if="activeMsg" class="text-[15px] md:text-[17px] leading-relaxed text-[var(--text-primary)]">
          <span>「{{ activeMsg.text }}</span><span v-if="isStreaming" class="stream-cursor" /><span>」</span>
        </p>
        <p v-else class="text-sm text-[var(--text-muted)]">
          {{ game.phaseHint }}
        </p>
      </div>

      <!-- Contextual Actions & Mention Bar -->
      <div class="px-4 md:px-5 pt-1 pb-2 flex items-center justify-between gap-2 flex-wrap">
        <div class="flex items-center gap-1.5 flex-wrap">
          <button
            v-if="isSheriffOrder"
            type="button"
            class="px-3 py-1 rounded-full text-xs font-semibold bg-[var(--accent-gold)] text-[#101522] cursor-pointer"
            @click="submitAction(1)"
          >
            从警左发言（顺时针）
          </button>
          <button
            v-if="isSheriffOrder"
            type="button"
            class="px-3 py-1 rounded-full text-xs font-semibold bg-[var(--accent-ice)] text-[#101522] cursor-pointer"
            @click="submitAction(2)"
          >
            从警右发言（逆时针）
          </button>
          <button
            v-if="canQuickWitchSave"
            type="button"
            class="px-3 py-1 rounded-full text-xs font-semibold bg-[var(--accent-emerald)] text-[#101522] flex items-center gap-1 cursor-pointer"
            @click="submitAction(game.witch!.wolf_victim)"
          >
            <HeartPulse class="w-3.5 h-3.5" /> 使用解药救 {{ game.witch!.wolf_victim }}号
          </button>
          <button
            v-if="game.permissions.can_sheriff_join"
            type="button"
            class="px-3 py-1 rounded-full text-xs font-semibold bg-[var(--accent-gold)] text-[#101522] flex items-center gap-1 cursor-pointer"
            @click="game.sendWs({ type: 'sheriff_join' })"
          >
            <Flag class="w-3.5 h-3.5" /> 上警竞选
          </button>
          <button
            v-if="game.permissions.can_sheriff_skip"
            type="button"
            class="px-3 py-1 rounded-full text-xs border border-[var(--glass-border-strong)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
            @click="game.sendWs({ type: 'sheriff_skip' })"
          >
            不上警
          </button>
          <button
            v-if="game.permissions.can_end_speech"
            type="button"
            class="px-3 py-1 rounded-full text-xs font-semibold bg-[var(--accent-ice)] text-[#101522] flex items-center gap-1 cursor-pointer"
            @click="game.sendWs({ type: 'end_speech' })"
          >
            <CheckCircle2 class="w-3.5 h-3.5" /> 结束发言
          </button>
          <button
            v-if="game.permissions.can_sheriff_withdraw"
            type="button"
            class="px-3 py-1 rounded-full text-xs border border-[var(--glass-border-strong)] text-[var(--text-secondary)] cursor-pointer"
            @click="game.sendWs({ type: 'sheriff_withdraw' })"
          >
            退水
          </button>
          <button
            v-if="game.permissions.can_act && game.permissions.allow_skip"
            type="button"
            class="px-3 py-1 rounded-full text-xs border border-[var(--glass-border-strong)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] cursor-pointer"
            @click="submitAction(null)"
          >
            {{ skipLabel }}
          </button>
          <button
            v-if="game.permissions.can_detonate"
            type="button"
            class="px-3 py-1 rounded-full text-xs font-semibold bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)] border border-[var(--accent-crimson)]/40 flex items-center gap-1 cursor-pointer"
            @click="ui.detonateOpen = true"
          >
            <Flame class="w-3.5 h-3.5" /> 翻牌自爆
          </button>
          <button
            v-if="game.phase === 'game_over' && game.isHost"
            type="button"
            class="px-3 py-1 rounded-full text-xs font-semibold bg-[var(--accent-gold)] text-[#101522] cursor-pointer"
            @click="game.postRoomAction('/reset')"
          >
            再来一局
          </button>

          <span
            v-if="game.permissions.my_submitted_action !== '__none__'"
            class="text-[11px] text-[var(--accent-emerald)] flex items-center gap-1"
          >
            <ShieldAlert class="w-3.5 h-3.5" />
            {{ game.permissions.my_submitted_action === null ? '已跳过' : `已选 ${game.permissions.my_submitted_action}号` }}
          </span>
        </div>

        <!-- Quick @Mention Chips -->
        <div v-if="game.permissions.can_speak && aliveOthers.length" class="hidden sm:flex items-center gap-1">
          <AtSign class="w-3 h-3 text-[var(--text-muted)]" />
          <button
            v-for="s in aliveOthers"
            :key="`at-${s.seat_id}`"
            type="button"
            class="px-1.5 py-0.5 rounded-md text-[10px] tabular-nums bg-[var(--glass-surface-subtle)] hover:bg-[var(--accent-ice-soft)] text-[var(--text-secondary)] hover:text-[var(--accent-ice)] cursor-pointer transition-colors"
            @click="insertMention(s.seat_id)"
          >
            {{ s.seat_id }}号
          </button>
        </div>
      </div>

      <!-- Active Quote Preview (+ one-click Challenge trigger) -->
      <div
        v-if="game.quoteTarget && (game.permissions.can_speak || game.permissions.can_challenge)"
        class="mx-4 md:mx-5 mb-1 px-2.5 py-1 rounded-lg bg-[var(--glass-surface-subtle)] border-l-2 border-[var(--accent-ice)] flex items-center justify-between gap-2 text-[11px]"
      >
        <span class="truncate text-[var(--text-secondary)]">
          引用 D{{ game.quoteTarget.day }} {{ game.quoteTarget.seat_id }}号：「{{ game.quoteTarget.text.slice(0, 60) }}」
        </span>
        <div class="flex items-center gap-1.5 shrink-0">
          <button
            v-if="game.permissions.can_challenge && game.quoteTarget.seat_id && game.quoteTarget.seat_id !== game.mySeatId && game.quoteTarget.channel === 'public'"
            type="button"
            class="px-2 py-0.5 rounded-full bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)] border border-[var(--accent-crimson)]/40 font-semibold cursor-pointer"
            @click="game.sendChallenge(game.quoteTarget.seat_id, game.quoteTarget.id, draft.trim() || `请就你在 D${game.quoteTarget.day} 的这段发言正面解释。`); draft = ''; game.setQuoteTarget(null)"
          >
            发起质询
          </button>
          <button type="button" class="text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer" @click="game.setQuoteTarget(null)">
            <X class="w-3 h-3" />
          </button>
        </div>
      </div>

      <!-- Input Row -->
      <form class="flex items-center gap-2 px-4 md:px-5 pb-3.5 pt-1" @submit.prevent="sendChat">
        <input
          ref="inputRef"
          v-model="draft"
          type="text"
          autocomplete="off"
          :disabled="!game.permissions.can_speak"
          :placeholder="inputPlaceholder"
          class="flex-1 h-10 px-4 rounded-full bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)] outline-none focus:border-[var(--accent-ice)] disabled:opacity-50"
        />
        <button
          type="submit"
          :disabled="!game.permissions.can_speak || !draft.trim()"
          class="h-10 px-4 rounded-full bg-[var(--accent-ice)] text-[#101522] text-sm font-semibold flex items-center gap-1.5 disabled:opacity-40 cursor-pointer shrink-0 transition-transform active:scale-95"
        >
          <Send class="w-3.5 h-3.5" /> 发送
        </button>
      </form>
    </GlassPanel>
  </div>
</template>
