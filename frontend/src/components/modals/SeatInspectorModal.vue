<script setup lang="ts">
import { DialogContent, DialogDescription, DialogOverlay, DialogPortal, DialogRoot, DialogTitle } from 'reka-ui'
import { AtSign, Crosshair, X } from 'lucide-vue-next'
import { computed, reactive, ref, watch } from 'vue'
import { CHARACTER_STYLES } from '../../data/characters'
import { NOTEBOOK_MARK_META, useNotebookStore } from '../../stores/notebookStore'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'
import type { NotebookMark } from '../../types/game'
import CharacterPortrait from '../stage/CharacterPortrait.vue'

const game = useGameStore()
const ui = useUiStore()
const notebook = useNotebookStore()

const open = computed({
  get: () => ui.inspectedSeatId !== null,
  set: (v: boolean) => {
    if (!v) ui.inspectedSeatId = null
  },
})

const seat = computed(() =>
  ui.inspectedSeatId !== null ? game.seats.find((s) => s.seat_id === ui.inspectedSeatId) ?? null : null
)

const entry = computed(() => (seat.value ? notebook.getEntry(seat.value.seat_id) : { mark: '' as NotebookMark, note: '' }))

const seatMessages = computed(() =>
  seat.value ? game.messages.filter((m) => m.kind === 'chat' && m.seat_id === seat.value?.seat_id) : []
)

const canSelectAsTarget = computed(
  () =>
    Boolean(
      seat.value &&
        game.permissions.can_act &&
        game.permissions.action_purpose !== 'sheriff_order' &&
        game.permissions.valid_targets.includes(seat.value.seat_id)
    )
)

const canSitHere = computed(
  () =>
    Boolean(
      seat.value &&
        game.phase === 'lobby' &&
        !game.isDemoMode &&
        seat.value.seat_id !== game.mySeatId &&
        (!seat.value.occupied || seat.value.is_ai)
    )
)

async function sitHere() {
  if (!seat.value) return
  await game.postRoomAction(`/seats/${seat.value.seat_id}/sit`, { name: game.nickname })
  ui.inspectedSeatId = null
  ui.showToast(`已切换至 ${seat.value.seat_id}号座位`)
}

const markOptions: Array<{ key: NotebookMark; label: string }> = [
  { key: 'good', label: '偏好' },
  { key: 'suspect', label: '存疑' },
  { key: 'wolf', label: '偏狼' },
  { key: 'god', label: '神职' },
  { key: 'villager', label: '平民' },
  { key: '', label: '清除' },
]

function chooseTarget() {
  if (!seat.value) return
  ui.pendingTarget = seat.value.seat_id
  ui.inspectedSeatId = null
}

const showModelBind = ref(false)
const modelForm = reactive({
  enabled: false,
  base_url: 'https://api.deepseek.com/v1',
  model: 'deepseek-chat',
  api_key: '',
})

watch(
  () => seat.value?.seat_id,
  (sid) => {
    showModelBind.value = false
    if (!sid) return
    const existing = game.config.seat_ai_overrides?.[String(sid)]
    modelForm.enabled = Boolean(existing?.enabled)
    modelForm.base_url = existing?.base_url || game.aiForm.base_url || 'https://api.deepseek.com/v1'
    modelForm.model = existing?.model || game.aiForm.model || 'deepseek-chat'
    modelForm.api_key = ''
  },
  { immediate: true }
)

async function saveSeatModel() {
  if (!seat.value) return
  await game.setSeatAiModel(seat.value.seat_id, { ...modelForm })
  ui.showToast(modelForm.enabled ? `${seat.value.seat_id}号已绑定：${modelForm.model}` : `${seat.value.seat_id}号已恢复默认AI`)
  showModelBind.value = false
}

const canPickCharacter = computed(
  () =>
    Boolean(
      seat.value &&
        game.phase === 'lobby' &&
        (game.isHost || seat.value.seat_id === game.mySeatId)
    )
)

const allCharacters = computed(() => Object.values(CHARACTER_STYLES))

async function pickCharacter(characterId: string) {
  if (!seat.value) return
  await game.changeSeatCharacter(seat.value.seat_id, characterId)
  ui.showToast(`已切换角色形象`)
}

const canBindSeatModel = computed(
  () => Boolean(seat.value && game.phase === 'lobby' && game.isHost && seat.value.is_ai && !game.isDemoMode)
)

const canToggleAiSeat = computed(
  () => Boolean(seat.value && game.phase === 'lobby' && game.isHost && (!seat.value.occupied || seat.value.is_ai) && !game.isDemoMode)
)

async function toggleAiSeat() {
  if (!seat.value) return
  await game.postRoomAction(`/seats/${seat.value.seat_id}/toggle-ai`)
  ui.inspectedSeatId = null
}

function mentionSeat() {
  if (!seat.value) return
  ui.queueMention(seat.value.seat_id)
  ui.inspectedSeatId = null
}
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-50 bg-black/45 backdrop-blur-sm" />
      <DialogContent
        v-if="seat"
        class="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[51] w-[400px] max-w-[92vw] ec-glass-strong rounded-[26px] p-5 outline-none"
      >
        <div class="flex items-start justify-between gap-3">
          <div class="flex items-center gap-3">
            <div class="w-14 h-14 rounded-2xl overflow-hidden bg-[var(--bg-elevated)] border border-[var(--glass-border)]">
              <CharacterPortrait :character-id="seat.character_id" :expression="seat.expression" size="md" />
            </div>
            <div>
              <DialogTitle class="font-display text-lg font-bold">
                {{ String(seat.seat_id).padStart(2, '0') }} · {{ seat.name || '空位' }}
              </DialogTitle>
              <DialogDescription class="text-xs text-[var(--text-muted)] mt-0.5">
                {{ seat.character_title || (seat.alive ? '存活' : '已出局') }} · {{ seat.alive ? '存活' : seat.eliminated_reason }}
              </DialogDescription>
            </div>
          </div>
          <button
            type="button"
            class="w-7 h-7 rounded-full grid place-items-center text-[var(--text-muted)] hover:bg-[var(--glass-surface-subtle)] cursor-pointer"
            @click="ui.inspectedSeatId = null"
          >
            <X class="w-4 h-4" />
          </button>
        </div>

        <!-- Private Deduction Notebook -->
        <div class="mt-4 rounded-2xl p-3 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
          <div class="text-[11px] font-semibold text-[var(--text-muted)] mb-2">个人推理标记 · 仅自己可见</div>
          <div class="flex flex-wrap gap-1.5 mb-2.5">
            <button
              v-for="opt in markOptions"
              :key="`mk-${opt.key}`"
              type="button"
              class="px-2.5 py-1 rounded-full text-xs font-semibold border cursor-pointer transition-colors"
              :class="
                entry.mark === opt.key && opt.key !== ''
                  ? 'bg-[var(--accent-gold)] text-[#101522] border-transparent'
                  : 'border-[var(--glass-border)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]'
              "
              @click="notebook.setMark(seat.seat_id, opt.key)"
            >
              {{ opt.label }}
            </button>
          </div>
          <textarea
            :value="entry.note"
            rows="2"
            placeholder="记录线索，例如：第1天力保3号、投票犹豫..."
            class="w-full rounded-xl px-3 py-2 text-xs bg-[var(--bg-base)]/40 border border-[var(--glass-border)] text-[var(--text-primary)] outline-none focus:border-[var(--accent-ice)] resize-none"
            @input="notebook.setNote(seat.seat_id, ($event.target as HTMLTextAreaElement).value)"
          />
        </div>

        <!-- Recent Speeches by this Seat -->
        <div class="mt-3 max-h-[120px] overflow-y-auto space-y-1.5">
          <div class="text-[11px] font-semibold text-[var(--text-muted)]">发言记录（{{ seatMessages.length }}）</div>
          <div v-if="!seatMessages.length" class="text-xs text-[var(--text-muted)]">暂无发言</div>
          <div
            v-for="m in seatMessages"
            :key="`sm-${m.id}`"
            class="text-xs rounded-lg px-2.5 py-1.5 bg-[var(--glass-surface-subtle)] text-[var(--text-secondary)]"
          >
            {{ m.text }}
          </div>
        </div>

        <!-- Lobby Character Picker (Host or Own Seat) -->
        <div v-if="canPickCharacter" class="mt-3 rounded-2xl p-3 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] space-y-2">
          <div class="text-xs font-semibold text-[var(--text-secondary)]">更换二游角色形象（与其他座位自动互换）</div>
          <div class="grid grid-cols-6 gap-1.5">
            <button
              v-for="ch in allCharacters"
              :key="`pick-${ch.id}`"
              type="button"
              :title="`${ch.name} · ${ch.title}`"
              class="relative aspect-[3/4] rounded-lg overflow-hidden border cursor-pointer transition-transform hover:scale-105"
              :class="seat.character_id === ch.id ? 'border-[var(--accent-gold)] ring-1 ring-[var(--accent-gold)]' : 'border-[var(--glass-border)] opacity-80 hover:opacity-100'"
              @click="pickCharacter(ch.id)"
            >
              <img v-if="ch.portraitUrl" :src="ch.portraitUrl" :alt="ch.name" class="w-full h-full object-cover object-top" />
              <span class="absolute inset-x-0 bottom-0 text-[8px] leading-tight bg-black/70 text-[#f3f1ea] truncate px-0.5 text-center">{{ ch.name }}</span>
            </button>
          </div>
        </div>

        <!-- Per-Seat Multi-LLM Arena Binding (Lobby Host Only) -->
        <div v-if="canBindSeatModel" class="mt-3 rounded-2xl p-3 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
          <div class="flex items-center justify-between text-xs">
            <span class="font-semibold text-[var(--text-secondary)]">独立模型绑定（多模型混战）</span>
            <button
              type="button"
              class="text-[11px] text-[var(--accent-ice)] cursor-pointer hover:underline"
              @click="showModelBind = !showModelBind"
            >
              {{ showModelBind ? '收起' : (modelForm.enabled ? `已绑:${modelForm.model}` : '配置') }}
            </button>
          </div>
          <div v-if="showModelBind" class="mt-2.5 space-y-2 text-xs">
            <label class="flex items-center gap-2 cursor-pointer">
              <input v-model="modelForm.enabled" type="checkbox" class="w-3.5 h-3.5 accent-[var(--accent-ice)]" />
              <span>为此座位单独启用指定大模型</span>
            </label>
            <input v-model="modelForm.base_url" class="w-full h-8 px-2.5 rounded-lg bg-[var(--bg-base)]/40 border border-[var(--glass-border)] outline-none" placeholder="Base URL" />
            <input v-model="modelForm.model" class="w-full h-8 px-2.5 rounded-lg bg-[var(--bg-base)]/40 border border-[var(--glass-border)] outline-none" placeholder="模型名称" />
            <input v-model="modelForm.api_key" type="password" class="w-full h-8 px-2.5 rounded-lg bg-[var(--bg-base)]/40 border border-[var(--glass-border)] outline-none" placeholder="API Key（留空保留原值/全局Key）" />
            <div class="flex justify-end">
              <button type="button" class="px-3 py-1 rounded-full text-[11px] font-semibold bg-[var(--accent-gold)] text-[#101522] cursor-pointer" @click="saveSeatModel">保存绑定</button>
            </div>
          </div>
        </div>

        <!-- Quick Actions -->
        <div class="mt-4 flex items-center justify-end gap-2 flex-wrap">
          <button
            v-if="canToggleAiSeat"
            type="button"
            class="px-3.5 py-1.5 rounded-full text-xs font-semibold border border-[var(--glass-border-strong)] cursor-pointer"
            @click="toggleAiSeat"
          >
            {{ seat.is_ai ? '设为' + '空位' : '填入 AI' }}
          </button>
          <button
            type="button"
            class="px-3.5 py-1.5 rounded-full text-xs font-semibold border border-[var(--glass-border-strong)] flex items-center gap-1 cursor-pointer"
            @click="mentionSeat"
          >
            <AtSign class="w-3.5 h-3.5" /> 提及
          </button>
          <button
            v-if="canSitHere"
            type="button"
            class="px-3.5 py-1.5 rounded-full text-xs font-semibold bg-[var(--accent-ice)] text-[#101522] cursor-pointer"
            @click="sitHere"
          >
            坐到此处
          </button>
          <button
            v-if="canSelectAsTarget"
            type="button"
            class="px-3.5 py-1.5 rounded-full text-xs font-semibold bg-[var(--accent-gold)] text-[#101522] flex items-center gap-1 cursor-pointer"
            @click="chooseTarget"
          >
            <Crosshair class="w-3.5 h-3.5" /> 选为目标
          </button>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>
