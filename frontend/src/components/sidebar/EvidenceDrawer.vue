<script setup lang="ts">
import { TabsContent, TabsList, TabsRoot, TabsTrigger } from 'reka-ui'
import { X, ScrollText, ShieldAlert, ArrowLeftRight, Vote, NotebookPen } from 'lucide-vue-next'
import { computed, ref } from 'vue'
import { NOTEBOOK_MARK_META, useNotebookStore } from '../../stores/notebookStore'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'
import type { GameMessage } from '../../types/game'
import GlassPanel from '../ui/GlassPanel.vue'

const game = useGameStore()
const ui = useUiStore()
const notebook = useNotebookStore()

const filterSeat = ref<string>('all')
const compareSeatA = ref<number>(1)
const compareSeatB = ref<number>(2)

const filteredMessages = computed(() => {
  if (filterSeat.value === 'all') return game.messages
  const sid = Number(filterSeat.value)
  return game.messages.filter((m) => m.seat_id === sid)
})

const seatOptions = computed(() => game.seats)
const contradictions = computed(() => game.publicEvidence?.contradictions ?? [])
const seatSummaries = computed(() => game.publicEvidence?.seat_summaries ?? [])

const compareSpeechesA = computed(() =>
  game.messages.filter((m) => m.kind === 'chat' && m.channel === 'public' && m.seat_id === compareSeatA.value).slice(-4)
)
const compareSpeechesB = computed(() =>
  game.messages.filter((m) => m.kind === 'chat' && m.channel === 'public' && m.seat_id === compareSeatB.value).slice(-4)
)

const compareVotesA = computed(() =>
  seatSummaries.value.find((s) => s.seat_id === compareSeatA.value)?.previous_votes ?? []
)
const compareVotesB = computed(() =>
  seatSummaries.value.find((s) => s.seat_id === compareSeatB.value)?.previous_votes ?? []
)

function quoteMessage(m: GameMessage) {
  game.setQuoteTarget(m)
  if (typeof window !== 'undefined' && window.innerWidth < 1024) {
    ui.drawerOpen = false
  }
}

function challengeFromEvidence(targetSeat: number, msgId: number, question: string) {
  game.sendChallenge(targetSeat, msgId, question)
}

function toneClass(tone: string) {
  if (tone === 'emerald') return 'bg-[var(--accent-emerald-soft)] text-[var(--accent-emerald)]'
  if (tone === 'gold') return 'bg-[var(--accent-gold-soft)] text-[var(--accent-gold)]'
  if (tone === 'crimson') return 'bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)]'
  if (tone === 'ice') return 'bg-[var(--accent-ice-soft)] text-[var(--accent-ice)]'
  return 'bg-[var(--glass-surface-subtle)] text-[var(--text-secondary)]'
}
</script>

<template>
  <aside
    class="fixed top-[68px] right-3 bottom-3 w-[320px] max-w-[88vw] z-40 transition-transform duration-250 ease-out"
    :class="ui.drawerOpen ? 'translate-x-0' : 'translate-x-[calc(100%+20px)]'"
  >
    <GlassPanel rounded="rounded-[24px]" class="w-full h-full flex flex-col overflow-hidden">
      <div class="flex items-center justify-between px-4 pt-3.5 pb-2">
        <div class="flex items-center gap-2">
          <span class="text-[var(--accent-gold)] text-xs">✦</span>
          <span class="font-display text-sm font-bold tracking-wider">智库档案</span>
          <span class="text-[9px] tracking-[0.16em] text-[var(--text-muted)]">DATA BANK</span>
        </div>
        <button
          type="button"
          class="w-7 h-7 rounded-full grid place-items-center text-[var(--text-muted)] hover:text-[var(--text-primary)] hover:bg-[var(--glass-surface-subtle)] cursor-pointer"
          @click="ui.drawerOpen = false"
        >
          <X class="w-4 h-4" />
        </button>
      </div>
      <div class="hsr-divider" />

      <TabsRoot v-model="ui.activeDrawerTab" class="flex-1 flex flex-col min-h-0">
        <TabsList class="grid grid-cols-5 gap-0.5 p-1 mx-2.5 mt-2 rounded-full bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
          <TabsTrigger value="log" title="发言记录" class="flex items-center justify-center py-1.5 rounded-full text-[10px] font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
            <ScrollText class="w-3 h-3" />
          </TabsTrigger>
          <TabsTrigger value="claims" title="公开承诺与矛盾" class="relative flex items-center justify-center py-1.5 rounded-full text-[10px] font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
            <ShieldAlert class="w-3 h-3" />
            <span v-if="contradictions.length" class="ml-0.5 text-[9px] text-[var(--accent-crimson)] font-bold">{{ contradictions.length }}</span>
          </TabsTrigger>
          <TabsTrigger value="compare" title="并排对照" class="flex items-center justify-center py-1.5 rounded-full text-[10px] font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
            <ArrowLeftRight class="w-3 h-3" />
          </TabsTrigger>
          <TabsTrigger value="votes" title="票型记录" class="flex items-center justify-center py-1.5 rounded-full text-[10px] font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
            <Vote class="w-3 h-3" />
          </TabsTrigger>
          <TabsTrigger value="notebook" title="推理笔记" class="flex items-center justify-center py-1.5 rounded-full text-[10px] font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
            <NotebookPen class="w-3 h-3" />
          </TabsTrigger>
        </TabsList>

        <!-- Tab 1: Speech Log with seat filter -->
        <TabsContent value="log" class="flex-1 flex flex-col min-h-0">
          <div class="px-3.5 pt-2 flex items-center justify-between gap-2 text-[10px]">
            <span class="text-[var(--text-muted)]">筛选座位</span>
            <select
              v-model="filterSeat"
              class="h-6 px-2 rounded-full bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-[var(--text-primary)] outline-none cursor-pointer"
            >
              <option value="all">全部记录</option>
              <option v-for="s in seatOptions" :key="`flt-${s.seat_id}`" :value="String(s.seat_id)">
                {{ s.seat_id }}号 {{ s.name }}
              </option>
            </select>
          </div>
          <div class="flex-1 overflow-y-auto px-3.5 py-2.5 space-y-2.5 min-h-0">
            <div v-if="!filteredMessages.length" class="text-xs text-[var(--text-muted)] text-center py-8">
              暂无议会记录
            </div>
            <div
              v-for="m in filteredMessages"
              :key="m.id"
              class="rounded-xl px-3 py-2 text-xs leading-relaxed border border-[var(--glass-border)]/60"
              :class="[
                m.kind === 'private' || m.channel === 'wolf' ? 'bg-[var(--accent-crimson-soft)]/50' : 'bg-[var(--glass-surface-subtle)]',
              ]"
            >
              <div v-if="m.kind === 'chat'" class="flex items-center justify-between text-[10px] text-[var(--text-muted)] mb-1">
                <span class="font-semibold text-[var(--text-secondary)]">{{ m.seat_id }}号 {{ m.sender_name }}</span>
                <div class="flex items-center gap-1.5">
                  <button
                    v-if="game.permissions.can_speak || game.permissions.can_challenge"
                    type="button"
                    class="text-[10px] text-[var(--accent-ice)] hover:underline cursor-pointer"
                    @click="quoteMessage(m)"
                  >引用</button>
                  <button
                    v-if="game.permissions.can_challenge && m.channel === 'public' && m.seat_id && m.seat_id !== game.mySeatId"
                    type="button"
                    class="text-[10px] text-[var(--accent-crimson)] hover:underline cursor-pointer"
                    @click="challengeFromEvidence(m.seat_id, m.id, `请解释你在 D${m.day} 的这段发言。`)"
                  >质询</button>
                  <span v-if="m.channel === 'wolf'" class="text-[var(--accent-crimson)]">狼队</span>
                  <span v-else class="tabular-nums">D{{ m.day }}</span>
                </div>
              </div>
              <div v-else class="text-[10px] text-[var(--accent-gold)] font-semibold mb-0.5">
                {{ m.kind === 'vote_summary' ? (m.meta?.title || '投票结果') : (m.kind === 'private' ? '秘密提示' : (m.kind === 'admin' ? '法官广播' : '系统公告')) }}
              </div>
              <div
                v-if="m.meta?.quote"
                class="mb-1 px-2 py-0.5 rounded bg-[var(--bg-base)]/40 border-l-2 border-[var(--accent-gold)] text-[10px] text-[var(--text-secondary)] truncate"
              >
                引用 D{{ m.meta.quote.day }} {{ m.meta.quote.seat_id }}号：{{ m.meta.quote.excerpt }}
              </div>
              <div class="text-[var(--text-primary)] whitespace-pre-wrap break-words">{{ m.text }}</div>
            </div>
          </div>
        </TabsContent>

        <!-- Tab 2: Public Claims & Contradictions -->
        <TabsContent value="claims" class="flex-1 overflow-y-auto px-3.5 py-3 space-y-2.5 min-h-0">
          <div v-if="contradictions.length" class="space-y-1.5">
            <div class="text-[10px] font-bold text-[var(--accent-crimson)] tracking-wider">公开立场冲突提醒</div>
            <div
              v-for="c in contradictions"
              :key="c.id"
              class="rounded-xl p-2.5 bg-[var(--accent-crimson-soft)]/45 border border-[var(--accent-crimson)]/45 text-[11px] space-y-1.5"
            >
              <div class="text-[var(--text-primary)] leading-relaxed">{{ c.summary }}</div>
              <div class="flex items-center justify-between text-[10px] text-[var(--text-muted)]">
                <span>D{{ c.day }} · 公开证据</span>
                <button
                  v-if="game.permissions.can_challenge && c.evidence_msg_ids.length && c.seats[0] !== game.mySeatId"
                  type="button"
                  class="px-2 py-0.5 rounded-full bg-[var(--accent-crimson)] text-white font-semibold cursor-pointer"
                  @click="challengeFromEvidence(c.seats[0], c.evidence_msg_ids[c.evidence_msg_ids.length - 1], `关于「${c.summary}」，请当场解释。`)"
                >引用质询</button>
              </div>
            </div>
          </div>

          <div class="text-[10px] font-bold text-[var(--accent-gold)] tracking-wider pt-1">各座位公开声明汇总</div>
          <div
            v-for="st in seatSummaries"
            :key="`cl-${st.seat_id}`"
            class="rounded-xl p-2.5 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-[11px] space-y-1"
          >
            <div class="flex items-center justify-between">
              <strong class="tabular-nums">{{ st.seat_id }}号 {{ st.name }}</strong>
              <span v-if="st.public_role_claim" class="px-1.5 py-0.5 rounded bg-[var(--accent-gold-soft)] text-[var(--accent-gold)] text-[10px]">
                自称 {{ st.public_role_claim }}
              </span>
            </div>
            <div v-if="st.claimed_checks.length" class="text-[10px] text-[var(--accent-ice)]">
              报验：{{ st.claimed_checks.map((ck) => `D${ck.day}:${ck.target}号${ck.result === 'wolf' ? '查杀' : '金水'}`).join('、') }}
            </div>
            <div v-if="st.supported_players.length" class="text-[10px] text-[var(--accent-emerald)]">
              曾维护：{{ st.supported_players.join('、') }}号
            </div>
            <div v-if="st.accused_players.length" class="text-[10px] text-[var(--accent-crimson)]">
              曾踩/投：{{ st.accused_players.join('、') }}号
            </div>
            <div v-if="!st.public_role_claim && !st.claimed_checks.length && !st.supported_players.length && !st.accused_players.length" class="text-[10px] text-[var(--text-muted)]">
              暂无明确公开声明
            </div>
          </div>
        </TabsContent>

        <!-- Tab 3: Side-by-side Seat Comparison -->
        <TabsContent value="compare" class="flex-1 overflow-y-auto px-3.5 py-3 space-y-2.5 min-h-0">
          <div class="grid grid-cols-2 gap-1.5 text-[10px]">
            <select v-model.number="compareSeatA" class="h-7 px-2 rounded-full bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] outline-none cursor-pointer">
              <option v-for="s in seatOptions" :key="`ca-${s.seat_id}`" :value="s.seat_id">{{ s.seat_id }}号 {{ s.name }}</option>
            </select>
            <select v-model.number="compareSeatB" class="h-7 px-2 rounded-full bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] outline-none cursor-pointer">
              <option v-for="s in seatOptions" :key="`cb-${s.seat_id}`" :value="s.seat_id">{{ s.seat_id }}号 {{ s.name }}</option>
            </select>
          </div>
          <div class="grid grid-cols-2 gap-2 text-[10px]">
            <div class="space-y-1.5">
              <div class="font-bold text-[var(--accent-gold)]">{{ compareSeatA }}号 发言与投票</div>
              <div v-for="m in compareSpeechesA" :key="`sa-${m.id}`" class="p-1.5 rounded-lg bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] leading-relaxed">
                <span class="text-[var(--text-muted)]">D{{ m.day }}：</span>{{ m.text }}
              </div>
              <div v-if="compareVotesA.length" class="p-1.5 rounded-lg bg-[var(--accent-ice-soft)]/35 border border-[var(--accent-ice)]/30">
                票型：{{ compareVotesA.map((v) => `D${v.day}→${v.target ?? '弃'}`).join(' ') }}
              </div>
            </div>
            <div class="space-y-1.5">
              <div class="font-bold text-[var(--accent-ice)]">{{ compareSeatB }}号 发言与投票</div>
              <div v-for="m in compareSpeechesB" :key="`sb-${m.id}`" class="p-1.5 rounded-lg bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] leading-relaxed">
                <span class="text-[var(--text-muted)]">D{{ m.day }}：</span>{{ m.text }}
              </div>
              <div v-if="compareVotesB.length" class="p-1.5 rounded-lg bg-[var(--accent-ice-soft)]/35 border border-[var(--accent-ice)]/30">
                票型：{{ compareVotesB.map((v) => `D${v.day}→${v.target ?? '弃'}`).join(' ') }}
              </div>
            </div>
          </div>
        </TabsContent>

        <!-- Tab 4: Votes -->
        <TabsContent value="votes" class="flex-1 overflow-y-auto px-3.5 py-3 space-y-3 min-h-0">
          <div v-if="!game.voteSummaries.length" class="text-xs text-[var(--text-muted)] text-center py-8">
            尚未产生投票记录
          </div>
          <div
            v-for="v in game.voteSummaries"
            :key="`vote-${v.id}`"
            class="rounded-xl p-3 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]"
          >
            <div class="text-xs font-bold text-[var(--accent-gold)] mb-1.5">{{ v.meta?.title || '投票统计' }}</div>
            <div class="text-xs text-[var(--text-primary)] whitespace-pre-wrap leading-relaxed">{{ v.text }}</div>
          </div>
        </TabsContent>

        <!-- Tab 5: Private Notebook -->
        <TabsContent value="notebook" class="flex-1 overflow-y-auto px-3.5 py-3 space-y-2 min-h-0">
          <div class="text-[11px] text-[var(--text-muted)] mb-2">
            私人推理笔记仅保存在本地浏览器，点击圆桌座位即可快速标记。
          </div>
          <div
            v-for="seat in game.seats"
            :key="`nb-${seat.seat_id}`"
            class="rounded-xl p-2.5 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] cursor-pointer hover:border-[var(--glass-border-strong)]"
            @click="ui.inspectedSeatId = seat.seat_id"
          >
            <div class="flex items-center justify-between gap-2">
              <span class="text-xs font-semibold tabular-nums">
                {{ seat.seat_id }}号 {{ seat.name || '空位' }}
              </span>
              <span
                v-if="notebook.getEntry(seat.seat_id).mark"
                class="px-1.5 py-0.5 rounded text-[10px] font-semibold"
                :class="toneClass(NOTEBOOK_MARK_META[notebook.getEntry(seat.seat_id).mark as Exclude<typeof notebook.entries[number]['mark'], ''>].tone)"
              >
                {{ NOTEBOOK_MARK_META[notebook.getEntry(seat.seat_id).mark as Exclude<typeof notebook.entries[number]['mark'], ''>].label }}
              </span>
            </div>
            <div v-if="notebook.getEntry(seat.seat_id).note" class="mt-1 text-[11px] text-[var(--text-secondary)]">
              {{ notebook.getEntry(seat.seat_id).note }}
            </div>
          </div>
        </TabsContent>
      </TabsRoot>
    </GlassPanel>
  </aside>
</template>
