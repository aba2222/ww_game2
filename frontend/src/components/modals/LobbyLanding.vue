<script setup lang="ts">
import { Motion } from 'motion-v'
import { Sparkles, Eye, Play, RefreshCw, Settings2, Cpu, SlidersHorizontal, Save, X } from 'lucide-vue-next'
import { computed, reactive, ref } from 'vue'
import { PHASE_LABELS, useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'
import type { CustomBoardTemplate } from '../../types/game'
import GlassPanel from '../ui/GlassPanel.vue'

const game = useGameStore()
const ui = useUiStore()
const selectedPreset = ref('6p')
const selectedDifficulty = ref<'novice' | 'standard' | 'arbiter'>('standard')
const enableChallenges = ref(true)
const joinCode = ref('')
const templateName = ref('')

const roleLabels: Array<[string, string, 'wolf' | 'god' | 'villager']> = [
  ['wolf', '狼人', 'wolf'],
  ['wolf_king', '狼王', 'wolf'],
  ['white_wolf_king', '白狼王', 'wolf'],
  ['wolf_beauty', '狼美人', 'wolf'],
  ['masquerade', '假面', 'wolf'],
  ['seer', '预言家', 'god'],
  ['witch', '女巫', 'god'],
  ['guard', '守卫', 'god'],
  ['hunter', '猎人', 'god'],
  ['idiot', '白痴', 'god'],
  ['gravekeeper', '守墓人', 'god'],
  ['dreamcatcher', '摄梦人', 'god'],
  ['dancer', '舞者', 'god'],
  ['villager', '村民', 'villager'],
]

const customForm = reactive({
  win_rule: 'side' as 'side' | 'city',
  enable_sheriff: true,
  witch_self_save_first_night: true,
  double_detonate_voids_badge: true,
  competitive_night_mask: true,
  role_counts: {
    wolf: 2,
    wolf_king: 0,
    white_wolf_king: 0,
    wolf_beauty: 0,
    masquerade: 0,
    seer: 1,
    witch: 1,
    guard: 0,
    hunter: 1,
    idiot: 0,
    gravekeeper: 0,
    dreamcatcher: 0,
    dancer: 0,
    villager: 3,
  } as Record<string, number>,
})

const wolfCount = computed(() =>
  (customForm.role_counts.wolf || 0) +
  (customForm.role_counts.wolf_king || 0) +
  (customForm.role_counts.white_wolf_king || 0) +
  (customForm.role_counts.wolf_beauty || 0) +
  (customForm.role_counts.masquerade || 0)
)
const villagerCount = computed(() => customForm.role_counts.villager || 0)
const godCount = computed(() =>
  (customForm.role_counts.seer || 0) +
  (customForm.role_counts.witch || 0) +
  (customForm.role_counts.guard || 0) +
  (customForm.role_counts.hunter || 0) +
  (customForm.role_counts.idiot || 0) +
  (customForm.role_counts.gravekeeper || 0) +
  (customForm.role_counts.dreamcatcher || 0) +
  (customForm.role_counts.dancer || 0)
)
const totalCustom = computed(() => wolfCount.value + godCount.value + villagerCount.value)

const customError = computed(() => {
  if (totalCustom.value < 4 || totalCustom.value > 12) return '总人数需在 4 至 12 人之间'
  if (wolfCount.value < 1) return '至少需要 1 名狼人阵营角色'
  if (godCount.value + villagerCount.value < 1) return '至少需要 1 名好人阵营角色'
  if (customForm.win_rule === 'side' && (godCount.value === 0 || villagerCount.value === 0)) {
    return '屠边规则需同时包含神职与村民（或切换为屠城）'
  }
  return ''
})

const balanceHint = computed(() => {
  if (customError.value) return ''
  if (wolfCount.value >= godCount.value + villagerCount.value) return '提示：狼人数量达到或超过好人，开局会极快失衡'
  if ((customForm.role_counts.seer || 0) === 0) return '提示：未配置预言家，好人信息获取难度较高'
  return ''
})

function stepCustomRole(key: string, delta: number) {
  const next = Math.max(0, (customForm.role_counts[key] || 0) + delta)
  if (delta > 0 && totalCustom.value >= 12) return
  customForm.role_counts[key] = next
}

function applyTemplate(tpl: CustomBoardTemplate) {
  customForm.win_rule = tpl.win_rule
  customForm.enable_sheriff = tpl.enable_sheriff
  customForm.witch_self_save_first_night = tpl.witch_self_save_first_night
  customForm.double_detonate_voids_badge = tpl.double_detonate_voids_badge
  customForm.competitive_night_mask = tpl.competitive_night_mask
  for (const [key] of roleLabels) {
    customForm.role_counts[key] = tpl.role_counts[key] ?? 0
  }
}

function saveCurrentTemplate() {
  if (customError.value) {
    ui.showToast(customError.value)
    return
  }
  const name = templateName.value.trim() || `${totalCustom.value}人自定义`
  game.saveCustomBoard({
    name,
    win_rule: customForm.win_rule,
    enable_sheriff: customForm.enable_sheriff,
    witch_self_save_first_night: customForm.witch_self_save_first_night,
    double_detonate_voids_badge: customForm.double_detonate_voids_badge,
    competitive_night_mask: customForm.competitive_night_mask,
    role_counts: { ...customForm.role_counts },
  })
  templateName.value = ''
}

function startSelected(spectator: boolean) {
  const extraOpts = {
    ai_difficulty: selectedDifficulty.value,
    enable_challenges: enableChallenges.value,
  }
  if (selectedPreset.value === 'custom') {
    if (customError.value) {
      ui.showToast(customError.value)
      return
    }
    game.createRoom('custom', spectator, {
      win_rule: customForm.win_rule,
      enable_sheriff: customForm.enable_sheriff,
      witch_self_save_first_night: customForm.witch_self_save_first_night,
      double_detonate_voids_badge: customForm.double_detonate_voids_badge,
      competitive_night_mask: customForm.competitive_night_mask,
      role_counts: { ...customForm.role_counts },
      ...extraOpts,
    })
    return
  }
  game.createRoom(selectedPreset.value, spectator, extraOpts)
}
</script>

<template>
  <div class="relative z-10 h-full w-full overflow-y-auto grid place-items-center p-4 md:p-6">
    <Motion
      :initial="{ opacity: 0, y: 16 }"
      :animate="{ opacity: 1, y: 0 }"
      :transition="{ duration: 0.42, ease: [0.22, 1, 0.36, 1] }"
      class="w-full max-w-[600px]"
    >
      <GlassPanel strong rounded="rounded-[30px]" class="p-6 md:p-8 space-y-5">
        <!-- Title Bar -->
        <div class="space-y-4">
          <div class="flex items-start justify-between gap-4">
            <div class="flex items-center gap-3.5">
              <div class="w-12 h-12 rounded-2xl bg-[var(--accent-gold-soft)] border border-[var(--accent-gold)]/55 grid place-items-center text-[var(--accent-gold)] shrink-0">
                <svg class="w-7 h-7" viewBox="0 0 32 32" fill="none" aria-hidden="true">
                  <circle cx="16" cy="16" r="12" stroke="currentColor" stroke-width="1.2" stroke-opacity="0.55" />
                  <path d="M16 4 Q17.2 14.8 28 16 Q17.2 17.2 16 28 Q14.8 17.2 4 16 Q14.8 14.8 16 4 Z" fill="currentColor" />
                </svg>
              </div>
              <div>
                <div class="flex items-center gap-2">
                  <h1 class="font-display text-2xl font-bold tracking-wider text-[var(--text-primary)]">星穹议会</h1>
                  <span class="px-1.5 py-0.5 rounded text-[9px] font-bold tracking-[0.18em] bg-[var(--accent-gold-soft)] text-[var(--accent-gold)] border border-[var(--accent-gold)]/35">ASTRAL</span>
                </div>
                <p class="text-xs text-[var(--text-muted)] mt-0.5">ASTRAL COUNCIL · 崩坏：星穹铁道风格 AI 狼人杀</p>
              </div>
            </div>
            <div class="flex items-center gap-1.5">
              <button
                type="button"
                class="px-2.5 py-1.5 rounded-full text-xs border border-[var(--glass-border)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] flex items-center gap-1 cursor-pointer"
                @click="ui.aiSettingsOpen = true"
              >
                <Cpu class="w-3.5 h-3.5" /> AI
              </button>
              <button
                type="button"
                class="px-2.5 py-1.5 rounded-full text-xs border border-[var(--glass-border)] text-[var(--text-secondary)] hover:text-[var(--text-primary)] flex items-center gap-1 cursor-pointer"
                @click="ui.settingsOpen = true"
              >
                <Settings2 class="w-3.5 h-3.5" /> 外观
              </button>
            </div>
          </div>
          <div class="hsr-divider" />
        </div>

        <!-- Nickname -->
        <div class="space-y-1.5">
          <label class="text-xs font-semibold text-[var(--text-secondary)] pl-1">你的称呼</label>
          <input
            v-model="game.nickname"
            type="text"
            maxlength="16"
            placeholder="输入昵称即可入座，无需密码或 Token"
            class="w-full h-11 px-4 rounded-2xl bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-sm text-[var(--text-primary)] outline-none focus:border-[var(--accent-ice)]"
          />
        </div>

        <!-- Presets + Custom Board Card -->
        <div class="space-y-2">
          <div class="text-xs font-semibold text-[var(--text-secondary)] pl-1">选择议会版型</div>
          <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <button
              v-for="(p, key) in game.presets"
              :key="key"
              type="button"
              class="rounded-2xl p-3 text-left border cursor-pointer transition-colors"
              :class="
                selectedPreset === key
                  ? 'bg-[var(--accent-ice-soft)] border-[var(--accent-ice)]/60'
                  : 'bg-[var(--glass-surface-subtle)] border-[var(--glass-border)] hover:border-[var(--glass-border-strong)]'
              "
              @click="selectedPreset = key"
            >
              <div class="text-sm font-bold text-[var(--text-primary)]">{{ p.label }}</div>
              <div class="text-[11px] text-[var(--text-muted)] mt-1 leading-snug">{{ p.desc }}</div>
            </button>

            <button
              type="button"
              class="rounded-2xl p-3 text-left border cursor-pointer transition-colors"
              :class="
                selectedPreset === 'custom'
                  ? 'bg-[var(--accent-gold-soft)] border-[var(--accent-gold)]/70'
                  : 'bg-[var(--glass-surface-subtle)] border-dashed border-[var(--glass-border-strong)] hover:border-[var(--accent-gold)]/50'
              "
              @click="selectedPreset = 'custom'"
            >
              <div class="text-sm font-bold text-[var(--text-primary)] flex items-center gap-1.5">
                <SlidersHorizontal class="w-3.5 h-3.5 text-[var(--accent-gold)]" /> 自定义版型
              </div>
              <div class="text-[11px] text-[var(--text-muted)] mt-1 leading-snug">自由搭配 4~12 人与规则模板</div>
            </button>
          </div>
        </div>

        <!-- Inline Custom Board Builder -->
        <div
          v-if="selectedPreset === 'custom'"
          class="rounded-2xl p-3.5 bg-[var(--glass-surface-subtle)] border border-[var(--accent-gold)]/35 space-y-3"
        >
          <!-- Saved templates -->
          <div v-if="game.savedCustomBoards.length" class="flex items-center gap-1.5 flex-wrap">
            <span class="text-[10px] text-[var(--text-muted)]">已保存：</span>
            <span
              v-for="tpl in game.savedCustomBoards"
              :key="tpl.name"
              class="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] bg-[var(--glass-surface-strong)] border border-[var(--glass-border)]"
            >
              <button type="button" class="cursor-pointer hover:text-[var(--accent-ice)]" @click="applyTemplate(tpl)">{{ tpl.name }}</button>
              <button type="button" class="text-[var(--text-muted)] hover:text-[var(--accent-crimson)] cursor-pointer" @click="game.deleteCustomBoard(tpl.name)">
                <X class="w-2.5 h-2.5" />
              </button>
            </span>
          </div>

          <!-- Tally & validation bar -->
          <div class="flex items-center justify-between gap-2 text-[11px] flex-wrap">
            <div class="flex items-center gap-2 tabular-nums">
              <span class="text-[var(--accent-crimson)] font-semibold">狼 {{ wolfCount }}</span>
              <span class="text-[var(--accent-gold)] font-semibold">神 {{ godCount }}</span>
              <span class="text-[var(--accent-emerald)] font-semibold">民 {{ villagerCount }}</span>
            </div>
            <span class="font-bold tabular-nums" :class="customError ? 'text-[var(--accent-crimson)]' : 'text-[var(--accent-emerald)]'">
              总计 {{ totalCustom }}/12 人
            </span>
          </div>
          <div v-if="customError" class="text-[11px] text-[var(--accent-crimson)] font-medium">{{ customError }}</div>
          <div v-else-if="balanceHint" class="text-[11px] text-[var(--accent-gold)]">{{ balanceHint }}</div>

          <!-- Role steppers -->
          <div class="grid grid-cols-3 sm:grid-cols-4 gap-1.5">
            <div
              v-for="[key, label, team] in roleLabels"
              :key="`cb-${key}`"
              class="rounded-xl px-2 py-1.5 bg-[var(--bg-base)]/35 border border-[var(--glass-border)] flex flex-col gap-1 text-[11px]"
            >
              <span
                class="text-center font-semibold truncate"
                :class="team === 'wolf' ? 'text-[var(--accent-crimson)]' : (team === 'god' ? 'text-[var(--accent-gold)]' : 'text-[var(--text-secondary)]')"
              >{{ label }}</span>
              <div class="flex items-center justify-between">
                <button type="button" class="w-5 h-5 rounded-full border border-[var(--glass-border)] cursor-pointer leading-none" @click="stepCustomRole(key, -1)">-</button>
                <span class="tabular-nums font-bold">{{ customForm.role_counts[key] }}</span>
                <button type="button" class="w-5 h-5 rounded-full border border-[var(--glass-border)] cursor-pointer leading-none" @click="stepCustomRole(key, 1)">+</button>
              </div>
            </div>
          </div>

          <!-- Win rule & key switches -->
          <div class="flex items-center gap-2 flex-wrap text-[11px]">
            <button
              type="button"
              class="px-2.5 py-1 rounded-full border font-semibold cursor-pointer"
              :class="customForm.win_rule === 'side' ? 'bg-[var(--accent-gold-soft)] border-[var(--accent-gold)] text-[var(--accent-gold)]' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
              @click="customForm.win_rule = 'side'"
            >屠边</button>
            <button
              type="button"
              class="px-2.5 py-1 rounded-full border font-semibold cursor-pointer"
              :class="customForm.win_rule === 'city' ? 'bg-[var(--accent-gold-soft)] border-[var(--accent-gold)] text-[var(--accent-gold)]' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
              @click="customForm.win_rule = 'city'"
            >屠城</button>
            <label class="inline-flex items-center gap-1 cursor-pointer">
              <input v-model="customForm.enable_sheriff" type="checkbox" class="w-3.5 h-3.5 accent-[var(--accent-ice)]" /> 警长
            </label>
            <label class="inline-flex items-center gap-1 cursor-pointer">
              <input v-model="customForm.witch_self_save_first_night" type="checkbox" class="w-3.5 h-3.5 accent-[var(--accent-ice)]" /> 首夜自救
            </label>
            <label class="inline-flex items-center gap-1 cursor-pointer">
              <input v-model="customForm.double_detonate_voids_badge" type="checkbox" class="w-3.5 h-3.5 accent-[var(--accent-ice)]" /> 双爆吞徽
            </label>
            <label class="inline-flex items-center gap-1 cursor-pointer">
              <input v-model="customForm.competitive_night_mask" type="checkbox" class="w-3.5 h-3.5 accent-[var(--accent-ice)]" /> 夜间遮罩
            </label>
          </div>

          <!-- Save template -->
          <div class="flex items-center gap-1.5">
            <input
              v-model="templateName"
              type="text"
              maxlength="20"
              placeholder="给当前自定义板子起个名..."
              class="flex-1 h-8 px-3 rounded-full bg-[var(--bg-base)]/40 border border-[var(--glass-border)] text-[11px] outline-none"
            />
            <button
              type="button"
              :disabled="Boolean(customError)"
              class="h-8 px-3 rounded-full border border-[var(--glass-border-strong)] text-[11px] font-semibold flex items-center gap-1 cursor-pointer disabled:opacity-40"
              @click="saveCurrentTemplate"
            >
              <Save class="w-3 h-3" /> 保存模板
            </button>
          </div>
        </div>

        <!-- AI Difficulty & Challenge Switch -->
        <div class="flex items-center justify-between gap-2 flex-wrap rounded-2xl px-3.5 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-[11px]">
          <div class="flex items-center gap-1.5">
            <span class="text-[var(--text-muted)] mr-0.5">AI 强度</span>
            <button
              v-for="item in ([['novice', '见习'], ['standard', '正式'], ['arbiter', '仲裁者']] as const)"
              :key="`diff-${item[0]}`"
              type="button"
              class="px-2.5 py-0.5 rounded-full border font-semibold cursor-pointer"
              :class="selectedDifficulty === item[0] ? 'bg-[var(--accent-gold)] text-[#101522] border-transparent' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
              @click="selectedDifficulty = item[0]"
            >{{ item[1] }}</button>
          </div>
          <label class="inline-flex items-center gap-1.5 cursor-pointer text-[var(--text-secondary)]">
            <input v-model="enableChallenges" type="checkbox" class="w-3.5 h-3.5 accent-[var(--accent-crimson)]" />
            <span>开启议会质询</span>
          </label>
        </div>

        <!-- Primary Actions -->
        <div class="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
          <button
            type="button"
            :disabled="game.busy || (selectedPreset === 'custom' && Boolean(customError))"
            class="sm:col-span-2 h-12 rounded-full hsr-btn-gold text-sm font-bold flex items-center justify-center gap-2 cursor-pointer transition-transform active:scale-97 disabled:opacity-45"
            @click="startSelected(false)"
          >
            <Sparkles class="w-4 h-4" />
            {{ game.busy ? '正在建立星轨...' : '跃迁开启 AI 对局' }}
          </button>
          <button
            type="button"
            :disabled="game.busy || (selectedPreset === 'custom' && Boolean(customError))"
            class="h-12 rounded-full border border-[var(--glass-border-strong)] bg-[var(--glass-surface-subtle)] text-sm font-semibold flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-45"
            @click="startSelected(true)"
          >
            <Eye class="w-4 h-4" /> 观战 AI
          </button>
        </div>

        <!-- Offline Demo Preview -->
        <button
          type="button"
          class="w-full py-2 rounded-full border border-dashed border-[var(--glass-border-strong)] text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)] flex items-center justify-center gap-1.5 cursor-pointer"
          @click="game.loadOfflineDemo()"
        >
          <Play class="w-3.5 h-3.5" /> 离线剧场演示（无需后端直接体验圆桌、流式对话与推理笔记）
        </button>

        <!-- Join Room -->
        <div class="flex items-center gap-2 pt-1">
          <input
            v-model="joinCode"
            type="text"
            maxlength="6"
            placeholder="输入 4 位房间号加入好友对局"
            class="flex-1 h-10 px-4 rounded-full bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-sm uppercase tracking-widest outline-none focus:border-[var(--accent-ice)]"
            @keyup.enter="game.joinRoom(joinCode, false)"
          />
          <button
            type="button"
            :disabled="!joinCode.trim() || game.busy"
            class="h-10 px-5 rounded-full border border-[var(--glass-border-strong)] bg-[var(--glass-surface-subtle)] text-sm font-semibold disabled:opacity-40 cursor-pointer"
            @click="game.joinRoom(joinCode, false)"
          >
            加入
          </button>
        </div>

        <!-- Active Rooms -->
        <div v-if="game.activeRooms.length" class="space-y-2">
          <div class="flex items-center justify-between text-xs text-[var(--text-muted)] px-1">
            <span>活跃房间</span>
            <button type="button" class="flex items-center gap-1 cursor-pointer hover:text-[var(--text-primary)]" @click="game.fetchRooms()">
              <RefreshCw class="w-3 h-3" /> 刷新
            </button>
          </div>
          <div class="space-y-1.5 max-h-[140px] overflow-y-auto">
            <div
              v-for="r in game.activeRooms"
              :key="r.code"
              class="rounded-2xl px-3.5 py-2.5 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] flex items-center justify-between gap-2 text-xs"
            >
              <div>
                <strong class="tracking-widest text-[var(--text-primary)]">{{ r.code }}</strong>
                <span class="ml-2 text-[var(--text-muted)]">
                  {{ r.player_count }}人 · 真人{{ r.humans }} AI{{ r.ais }} · {{ PHASE_LABELS[r.phase as keyof typeof PHASE_LABELS] || r.phase }}
                </span>
              </div>
              <div class="flex gap-1.5">
                <button type="button" class="px-2.5 py-1 rounded-full bg-[var(--accent-ice)] text-[#101522] font-semibold cursor-pointer" @click="game.joinRoom(r.code, false)">加入</button>
                <button type="button" class="px-2.5 py-1 rounded-full border border-[var(--glass-border)] cursor-pointer" @click="game.joinRoom(r.code, true)">观战</button>
              </div>
            </div>
          </div>
        </div>
      </GlassPanel>
    </Motion>
  </div>
</template>
