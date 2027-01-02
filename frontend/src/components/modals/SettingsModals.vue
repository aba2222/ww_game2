<script setup lang="ts">
import { DialogContent, DialogDescription, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from 'reka-ui'
import { computed, reactive, ref, watch } from 'vue'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'

const game = useGameStore()
const ui = useUiStore()

const roleLabels: Array<[string, string]> = [
  ['wolf', '狼人'],
  ['wolf_king', '狼王'],
  ['white_wolf_king', '白狼王'],
  ['wolf_beauty', '狼美人'],
  ['masquerade', '假面'],
  ['seer', '预言家'],
  ['witch', '女巫'],
  ['guard', '守卫'],
  ['hunter', '猎人'],
  ['idiot', '白痴'],
  ['gravekeeper', '守墓人'],
  ['dreamcatcher', '摄梦人'],
  ['dancer', '舞者'],
  ['villager', '村民'],
]

const rulesForm = reactive({
  win_rule: 'side' as 'side' | 'city',
  enable_sheriff: true,
  witch_self_save_first_night: true,
  double_detonate_voids_badge: true,
  wwk_drag_disables_hunter: true,
  first_night_dead_can_run_sheriff: true,
  competitive_night_mask: true,
  fixed_night_window: false,
  enable_challenges: false,
  ai_difficulty: 'standard' as 'novice' | 'standard' | 'arbiter',
  ai_speed: 'normal' as 'normal' | 'fast',
  speech_seconds: 45,
  role_counts: {
    wolf: 1,
    wolf_king: 1,
    white_wolf_king: 0,
    wolf_beauty: 0,
    masquerade: 0,
    seer: 1,
    witch: 1,
    guard: 1,
    hunter: 0,
    idiot: 0,
    gravekeeper: 0,
    dreamcatcher: 0,
    dancer: 0,
    villager: 1,
  } as Record<string, number>,
})

watch(
  () => ui.rulesOpen,
  (open) => {
    if (open) {
      rulesForm.win_rule = game.config.win_rule
      rulesForm.enable_sheriff = game.config.enable_sheriff
      rulesForm.witch_self_save_first_night = game.config.witch_self_save_first_night
      rulesForm.double_detonate_voids_badge = game.config.double_detonate_voids_badge ?? true
      rulesForm.wwk_drag_disables_hunter = game.config.wwk_drag_disables_hunter ?? true
      rulesForm.first_night_dead_can_run_sheriff = game.config.first_night_dead_can_run_sheriff ?? true
      rulesForm.competitive_night_mask = game.config.competitive_night_mask ?? true
      rulesForm.fixed_night_window = game.config.fixed_night_window ?? false
      rulesForm.enable_challenges = game.config.enable_challenges ?? false
      rulesForm.ai_difficulty = game.config.ai_difficulty || 'standard'
      rulesForm.ai_speed = game.config.ai_speed || 'normal'
      rulesForm.speech_seconds = game.config.speech_seconds
      rulesForm.role_counts = {
        wolf: game.config.role_counts.wolf ?? 0,
        wolf_king: game.config.role_counts.wolf_king ?? 0,
        white_wolf_king: game.config.role_counts.white_wolf_king ?? 0,
        wolf_beauty: game.config.role_counts.wolf_beauty ?? 0,
        masquerade: game.config.role_counts.masquerade ?? 0,
        seer: game.config.role_counts.seer ?? 0,
        witch: game.config.role_counts.witch ?? 0,
        guard: game.config.role_counts.guard ?? 0,
        hunter: game.config.role_counts.hunter ?? 0,
        idiot: game.config.role_counts.idiot ?? 0,
        gravekeeper: game.config.role_counts.gravekeeper ?? 0,
        dreamcatcher: game.config.role_counts.dreamcatcher ?? 0,
        dancer: game.config.role_counts.dancer ?? 0,
        villager: game.config.role_counts.villager ?? 0,
      }
    }
  }
)

const totalRoles = computed(() => Object.values(rulesForm.role_counts).reduce((a, b) => a + (Number(b) || 0), 0))

function stepRole(key: string, delta: number) {
  rulesForm.role_counts[key] = Math.max(0, (Number(rulesForm.role_counts[key]) || 0) + delta)
}

async function saveRules() {
  if (totalRoles.value < 4) {
    ui.showToast('总人数至少需要 4 人')
    return
  }
  await game.postRoomAction('/config', {
    win_rule: rulesForm.win_rule,
    enable_sheriff: rulesForm.enable_sheriff,
    witch_self_save_first_night: rulesForm.witch_self_save_first_night,
    double_detonate_voids_badge: rulesForm.double_detonate_voids_badge,
    wwk_drag_disables_hunter: rulesForm.wwk_drag_disables_hunter,
    first_night_dead_can_run_sheriff: rulesForm.first_night_dead_can_run_sheriff,
    competitive_night_mask: rulesForm.competitive_night_mask,
    fixed_night_window: rulesForm.fixed_night_window,
    enable_challenges: rulesForm.enable_challenges,
    ai_difficulty: rulesForm.ai_difficulty,
    ai_speed: rulesForm.ai_speed,
    speech_seconds: Number(rulesForm.speech_seconds),
    role_counts: { ...rulesForm.role_counts },
    auto_fill_ai: true,
  })
  ui.rulesOpen = false
  ui.showToast(`规则已更新（共 ${totalRoles.value} 人）`)
}

function fillAiPreset(kind: 'deepseek' | 'openai' | 'ollama') {
  game.aiForm.enabled = true
  if (kind === 'deepseek') {
    game.aiForm.base_url = 'https://api.deepseek.com/v1'
    game.aiForm.model = 'deepseek-chat'
  } else if (kind === 'openai') {
    game.aiForm.base_url = 'https://api.openai.com/v1'
    game.aiForm.model = 'gpt-4o-mini'
  } else {
    game.aiForm.base_url = 'http://127.0.0.1:11434/v1'
    game.aiForm.model = 'qwen2.5:7b'
    game.aiForm.api_key = 'ollama'
  }
}

const aiTesting = ref(false)
const aiTestResult = ref<{ ok: boolean; detail: string } | null>(null)

async function runAiTest() {
  aiTesting.value = true
  aiTestResult.value = null
  const res = await game.testAiConnection()
  aiTestResult.value = { ok: res.ok, detail: res.detail }
  aiTesting.value = false
}

function confirmDetonate() {
  ui.detonateOpen = false
  game.sendWs({ type: 'detonate' })
}
</script>

<template>
  <!-- Appearance & Low-Effects Modal -->
  <DialogRoot v-model:open="ui.settingsOpen">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-50 bg-black/45 backdrop-blur-sm" />
      <DialogContent class="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[51] w-[400px] max-w-[92vw] ec-glass-strong rounded-[26px] p-6 outline-none space-y-4">
        <div>
          <DialogTitle class="font-display text-lg font-bold">外观与渲染</DialogTitle>
          <DialogDescription class="text-xs text-[var(--text-muted)] mt-1">所有材质均已采用静态五层零闪烁架构</DialogDescription>
        </div>

        <div class="grid grid-cols-2 gap-2.5">
          <button
            type="button"
            class="rounded-2xl p-3 text-left border cursor-pointer"
            :class="ui.theme === 'eclipse' ? 'border-[var(--accent-gold)] bg-[var(--accent-gold-soft)]' : 'border-[var(--glass-border)] bg-[var(--glass-surface-subtle)]'"
            @click="ui.setTheme('eclipse')"
          >
            <div class="text-sm font-bold">星海跃迁（暗夜）</div>
            <div class="text-[11px] text-[var(--text-muted)] mt-0.5">深空星轨 · 鎏金玻璃</div>
          </button>
          <button
            type="button"
            class="rounded-2xl p-3 text-left border cursor-pointer"
            :class="ui.theme === 'daylight' ? 'border-[var(--accent-gold)] bg-[var(--accent-gold-soft)]' : 'border-[var(--glass-border)] bg-[var(--glass-surface-subtle)]'"
            @click="ui.setTheme('daylight')"
          >
            <div class="text-sm font-bold">观景白昼（鎏金）</div>
            <div class="text-[11px] text-[var(--text-muted)] mt-0.5">观景车厢 · 暖白鎏金</div>
          </button>
        </div>

        <label class="flex items-center justify-between gap-3 rounded-2xl px-3.5 py-2.5 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer text-xs">
          <span>列车环境音与动态声场（昼夜混音）</span>
          <input
            type="checkbox"
            :checked="ui.ambienceEnabled"
            class="w-4 h-4 accent-[var(--accent-gold)]"
            @change="ui.setAmbience(($event.target as HTMLInputElement).checked)"
          />
        </label>

        <label class="flex items-center justify-between gap-3 rounded-2xl px-3.5 py-2.5 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer text-xs">
          <span>低特效模式（关闭背景模糊，适合老旧集显）</span>
          <input
            type="checkbox"
            :checked="ui.lowEffects"
            class="w-4 h-4 accent-[var(--accent-ice)]"
            @change="ui.setLowEffects(($event.target as HTMLInputElement).checked)"
          />
        </label>

        <div class="flex justify-end">
          <button type="button" class="px-4 py-1.5 rounded-full text-xs font-semibold bg-[var(--accent-ice)] text-[#101522] cursor-pointer" @click="ui.settingsOpen = false">
            完成
          </button>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>

  <!-- AI Engine Modal -->
  <DialogRoot v-model:open="ui.aiSettingsOpen">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-50 bg-black/45 backdrop-blur-sm" />
      <DialogContent class="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[51] w-[440px] max-w-[92vw] ec-glass-strong rounded-[26px] p-6 outline-none space-y-4">
        <div>
          <DialogTitle class="font-display text-lg font-bold">AI 引擎设置</DialogTitle>
          <DialogDescription class="text-xs text-[var(--text-muted)] mt-1">
            默认内置 12 位学院人格本地 AI（零配置即玩），也支持接入 OpenAI 兼容流式大模型。
          </DialogDescription>
        </div>

        <div class="flex gap-1.5 flex-wrap">
          <button type="button" class="px-2.5 py-1 rounded-full text-xs border border-[var(--glass-border)] cursor-pointer" @click="fillAiPreset('deepseek')">DeepSeek</button>
          <button type="button" class="px-2.5 py-1 rounded-full text-xs border border-[var(--glass-border)] cursor-pointer" @click="fillAiPreset('openai')">OpenAI</button>
          <button type="button" class="px-2.5 py-1 rounded-full text-xs border border-[var(--glass-border)] cursor-pointer" @click="fillAiPreset('ollama')">本地 Ollama</button>
        </div>

        <div class="space-y-2.5">
          <label class="flex items-center gap-2 text-xs font-semibold cursor-pointer">
            <input v-model="game.aiForm.enabled" type="checkbox" class="w-4 h-4 accent-[var(--accent-ice)]" />
            <span>启用外部大模型驱动 AI 流式发言与决策</span>
          </label>
          <input v-model="game.aiForm.base_url" class="w-full h-10 px-3.5 rounded-xl bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-xs outline-none" placeholder="Base URL" />
          <input v-model="game.aiForm.model" class="w-full h-10 px-3.5 rounded-xl bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-xs outline-none" placeholder="模型名" />
          <input v-model="game.aiForm.api_key" type="password" class="w-full h-10 px-3.5 rounded-xl bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-xs outline-none" placeholder="API Key（仅保存在当前会话）" />
        </div>

        <div v-if="aiTestResult" class="text-xs px-3 py-1.5 rounded-xl bg-[var(--glass-surface-subtle)]" :class="aiTestResult.ok ? 'text-[var(--accent-emerald)]' : 'text-[var(--accent-crimson)]'">
          {{ aiTestResult.detail }}
        </div>

        <div class="flex items-center justify-between gap-2">
          <button
            type="button"
            :disabled="aiTesting"
            class="px-3.5 py-1.5 rounded-full text-xs border border-[var(--glass-border-strong)] cursor-pointer disabled:opacity-45"
            @click="runAiTest"
          >
            {{ aiTesting ? '测试中...' : '测试连接' }}
          </button>
          <div class="flex justify-end gap-2">
            <button type="button" class="px-4 py-1.5 rounded-full text-xs border border-[var(--glass-border)] cursor-pointer" @click="ui.aiSettingsOpen = false">取消</button>
            <button type="button" class="px-4 py-1.5 rounded-full text-xs font-semibold bg-[var(--accent-gold)] text-[#101522] cursor-pointer" @click="game.saveAiConfig()">保存</button>
          </div>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>

  <!-- Room Rules Modal (Host Lobby Only) -->
  <DialogRoot v-model:open="ui.rulesOpen">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
      <DialogContent class="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[51] w-[460px] max-w-[92vw] max-h-[88vh] overflow-y-auto ec-glass-strong rounded-[26px] p-6 outline-none space-y-4">
        <div>
          <DialogTitle class="font-display text-lg font-bold">对局规则与自定义版型</DialogTitle>
          <DialogDescription class="text-xs text-[var(--text-muted)] mt-1">保存后自动调整座位数并用 AI 补齐空位</DialogDescription>
        </div>

        <div class="grid grid-cols-2 gap-2 text-xs">
          <button
            type="button"
            class="rounded-xl py-2 border font-semibold cursor-pointer"
            :class="rulesForm.win_rule === 'side' ? 'bg-[var(--accent-gold-soft)] border-[var(--accent-gold)] text-[var(--accent-gold)]' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
            @click="rulesForm.win_rule = 'side'"
          >屠边规则</button>
          <button
            type="button"
            class="rounded-xl py-2 border font-semibold cursor-pointer"
            :class="rulesForm.win_rule === 'city' ? 'bg-[var(--accent-gold-soft)] border-[var(--accent-gold)] text-[var(--accent-gold)]' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
            @click="rulesForm.win_rule = 'city'"
          >屠城规则</button>
        </div>

        <div class="space-y-2 text-xs">
          <label class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer">
            <span>开启首日警长竞选</span>
            <input v-model="rulesForm.enable_sheriff" type="checkbox" class="w-4 h-4 accent-[var(--accent-ice)]" />
          </label>
          <label class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer">
            <span>允许女巫首夜自救</span>
            <input v-model="rulesForm.witch_self_save_first_night" type="checkbox" class="w-4 h-4 accent-[var(--accent-ice)]" />
          </label>
          <label class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer">
            <span>双爆吞警徽</span>
            <input v-model="rulesForm.double_detonate_voids_badge" type="checkbox" class="w-4 h-4 accent-[var(--accent-ice)]" />
          </label>
          <label class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer">
            <span>白狼王带走猎人时禁枪</span>
            <input v-model="rulesForm.wwk_drag_disables_hunter" type="checkbox" class="w-4 h-4 accent-[var(--accent-ice)]" />
          </label>
          <label class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer">
            <span>首夜倒牌者允许上警</span>
            <input v-model="rulesForm.first_night_dead_can_run_sheriff" type="checkbox" class="w-4 h-4 accent-[var(--accent-ice)]" />
          </label>
          <label class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer">
            <span>竞技夜间遮罩（防神职存亡泄露）</span>
            <input v-model="rulesForm.competitive_night_mask" type="checkbox" class="w-4 h-4 accent-[var(--accent-ice)]" />
          </label>
          <label class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer">
            <span>固定夜间填充时间窗（已死神职占位）</span>
            <input v-model="rulesForm.fixed_night_window" type="checkbox" class="w-4 h-4 accent-[var(--accent-ice)]" />
          </label>
          <label class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer">
            <span>开启「议会质询」（引用证据发起追问）</span>
            <input v-model="rulesForm.enable_challenges" type="checkbox" class="w-4 h-4 accent-[var(--accent-crimson)]" />
          </label>
          <div class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
            <span>AI 行为强度</span>
            <div class="flex gap-1">
              <button
                v-for="item in ([['novice', '见习'], ['standard', '正式'], ['arbiter', '仲裁者']] as const)"
                :key="`rd-${item[0]}`"
                type="button"
                class="px-2 py-0.5 rounded-full border cursor-pointer"
                :class="rulesForm.ai_difficulty === item[0] ? 'bg-[var(--accent-gold)] text-[#101522] border-transparent font-semibold' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
                @click="rulesForm.ai_difficulty = item[0]"
              >{{ item[1] }}</button>
            </div>
          </div>
          <div class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
            <span>AI 行动节奏</span>
            <div class="flex gap-1.5">
              <button
                type="button"
                class="px-2.5 py-0.5 rounded-full border cursor-pointer"
                :class="rulesForm.ai_speed === 'normal' ? 'bg-[var(--accent-ice)] text-[#101522] border-transparent font-semibold' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
                @click="rulesForm.ai_speed = 'normal'"
              >标准</button>
              <button
                type="button"
                class="px-2.5 py-0.5 rounded-full border cursor-pointer"
                :class="rulesForm.ai_speed === 'fast' ? 'bg-[var(--accent-gold)] text-[#101522] border-transparent font-semibold' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
                @click="rulesForm.ai_speed = 'fast'"
              >极速</button>
            </div>
          </div>
          <div class="flex items-center justify-between rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
            <span>每人发言时长</span>
            <div class="flex gap-1.5">
              <button
                v-for="sec in [30, 45, 60]"
                :key="`sec-${sec}`"
                type="button"
                class="px-2.5 py-0.5 rounded-full border cursor-pointer tabular-nums"
                :class="rulesForm.speech_seconds === sec ? 'bg-[var(--accent-ice)] text-[#101522] border-transparent font-semibold' : 'border-[var(--glass-border)] text-[var(--text-secondary)]'"
                @click="rulesForm.speech_seconds = sec"
              >{{ sec }}s</button>
            </div>
          </div>
        </div>

        <div class="space-y-2">
          <div class="flex items-center justify-between text-xs">
            <span class="font-semibold text-[var(--text-secondary)]">自定义角色数量</span>
            <span class="tabular-nums font-bold" :class="totalRoles >= 4 ? 'text-[var(--accent-emerald)]' : 'text-[var(--accent-crimson)]'">
              总计 {{ totalRoles }} 人
            </span>
          </div>
          <div class="grid grid-cols-2 sm:grid-cols-3 gap-2">
            <div
              v-for="[key, label] in roleLabels"
              :key="`rc-${key}`"
              class="rounded-xl p-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] flex flex-col gap-1.5 text-xs"
            >
              <span class="font-semibold text-center">{{ label }}</span>
              <div class="flex items-center justify-between">
                <button type="button" class="w-6 h-6 rounded-full border border-[var(--glass-border)] cursor-pointer" @click="stepRole(key, -1)">-</button>
                <span class="tabular-nums font-bold">{{ rulesForm.role_counts[key] }}</span>
                <button type="button" class="w-6 h-6 rounded-full border border-[var(--glass-border)] cursor-pointer" @click="stepRole(key, 1)">+</button>
              </div>
            </div>
          </div>
        </div>

        <div class="flex justify-end gap-2">
          <button type="button" class="px-4 py-1.5 rounded-full text-xs border border-[var(--glass-border)] cursor-pointer" @click="ui.rulesOpen = false">取消</button>
          <button type="button" class="px-4 py-1.5 rounded-full text-xs font-semibold bg-[var(--accent-gold)] text-[#101522] cursor-pointer" @click="saveRules">保存规则</button>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>

  <!-- Quick Rules & Terminology Cheatsheet Modal (from werewolf-guide) -->
  <DialogRoot v-model:open="ui.guideOpen">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm" />
      <DialogContent class="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[51] w-[500px] max-w-[94vw] max-h-[85vh] overflow-y-auto ec-glass-strong rounded-[26px] p-6 outline-none space-y-4">
        <div>
          <DialogTitle class="font-display text-lg font-bold">规则与术语速查</DialogTitle>
          <DialogDescription class="text-xs text-[var(--text-muted)] mt-1">基于《狼人杀入门指南》整理</DialogDescription>
        </div>

        <div class="space-y-2 text-xs leading-relaxed">
          <div class="font-semibold text-[var(--accent-gold)]">关键角色技能</div>
          <div class="rounded-xl p-3 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] space-y-1.5 text-[var(--text-secondary)]">
            <p><strong class="text-[var(--text-primary)]">白狼王：</strong>白天或警上主动翻牌自爆时，可额外带走一名存活玩家（被放逐或被毒不可开枪）。</p>
            <p><strong class="text-[var(--text-primary)]">狼美人：</strong>每晚魅惑一名非狼玩家，狼美人出局时被魅惑者殉情且不可开枪；狼美人不可自爆。</p>
            <p><strong class="text-[var(--text-primary)]">守墓人：</strong>从第 2 夜起自动得知上一轮白天被放逐玩家的阵营（好人/狼人）。</p>
            <p><strong class="text-[var(--text-primary)]">摄梦人：</strong>每晚令一名玩家入梦免疫狼刀与毒药；摄梦人夜死则其连带死亡，连续两晚同目标则梦死。</p>
            <p><strong class="text-[var(--text-primary)]">狼王：</strong>被放逐或被猎人带走时可开枪带走一人（自爆或被毒不可开枪）。</p>
            <p><strong class="text-[var(--text-primary)]">白痴：</strong>被白天放逐投票出局时自动翻牌免死并公开身份，失去投票权与警长资格，但可继续发言。</p>
            <p><strong class="text-[var(--text-primary)]">守卫 / 女巫：</strong>守卫不能连守同一人；女巫同晚只能用一瓶药；同守同救会触发「奶穿」致死。</p>
          </div>
        </div>

        <div class="space-y-2 text-xs leading-relaxed">
          <div class="font-semibold text-[var(--accent-ice)]">常见术语</div>
          <div class="grid grid-cols-2 gap-2 text-[var(--text-secondary)]">
            <div class="rounded-lg p-2 bg-[var(--glass-surface-subtle)]"><strong class="text-[var(--text-primary)]">金水 / 查杀：</strong>预言家验出好人 / 狼人</div>
            <div class="rounded-lg p-2 bg-[var(--glass-surface-subtle)]"><strong class="text-[var(--text-primary)]">银水：</strong>女巫解药救活的目标</div>
            <div class="rounded-lg p-2 bg-[var(--glass-surface-subtle)]"><strong class="text-[var(--text-primary)]">悍跳：</strong>狼人伪装预言家抢警徽</div>
            <div class="rounded-lg p-2 bg-[var(--glass-surface-subtle)]"><strong class="text-[var(--text-primary)]">屠边 / 屠城：</strong>杀光神或民 / 杀光全好人</div>
            <div class="rounded-lg p-2 bg-[var(--glass-surface-subtle)]"><strong class="text-[var(--text-primary)]">警徽流：</strong>警长提前留好的后续查验顺序</div>
            <div class="rounded-lg p-2 bg-[var(--glass-surface-subtle)]"><strong class="text-[var(--text-primary)]">PK 复投：</strong>平票发言后由非 PK 玩家重投</div>
          </div>
        </div>

        <div class="flex justify-end">
          <button type="button" class="px-4 py-1.5 rounded-full text-xs font-semibold bg-[var(--accent-ice)] text-[#101522] cursor-pointer" @click="ui.guideOpen = false">
            知道了
          </button>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>

  <!-- Detonate Confirm Modal -->
  <DialogRoot v-model:open="ui.detonateOpen">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
      <DialogContent class="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[51] w-[380px] max-w-[92vw] ec-glass-strong rounded-[26px] p-6 outline-none space-y-4">
        <DialogTitle class="font-display text-lg font-bold text-[var(--accent-crimson)]">确认翻牌自爆？</DialogTitle>
        <DialogDescription class="text-xs leading-relaxed text-[var(--text-secondary)]">
          {{ game.myRole?.key === 'white_wolf_king' ? '白狼王自爆后可额外开枪带走一名存活玩家，随后当前白天立即终止并入夜。' : '自爆后你将立即出局，当前白天阶段立刻终止并直接进入黑夜。' }}
        </DialogDescription>
        <div class="flex justify-end gap-2">
          <button type="button" class="px-4 py-1.5 rounded-full text-xs border border-[var(--glass-border)] cursor-pointer" @click="ui.detonateOpen = false">取消</button>
          <button type="button" class="px-4 py-1.5 rounded-full text-xs font-semibold bg-[var(--accent-crimson)] text-white cursor-pointer" @click="confirmDetonate">确认自爆</button>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>
