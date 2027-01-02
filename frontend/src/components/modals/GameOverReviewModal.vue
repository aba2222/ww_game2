<script setup lang="ts">
import { DialogContent, DialogDescription, DialogOverlay, DialogPortal, DialogRoot, DialogTitle, TabsContent, TabsList, TabsRoot, TabsTrigger } from 'reka-ui'
import { GitBranch } from 'lucide-vue-next'
import { computed, ref, watch } from 'vue'
import { getRoleCardMeta } from '../../data/roleCards'
import { NOTEBOOK_MARK_META, useNotebookStore } from '../../stores/notebookStore'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'
import CharacterPortrait from '../stage/CharacterPortrait.vue'
import StarRailSettlementCard from './StarRailSettlementCard.vue'

const game = useGameStore()
const ui = useUiStore()
const notebook = useNotebookStore()
const activeTab = ref('identities')
const showSettlementFirst = ref(true)

watch(
  () => game.phase,
  (p) => {
    if (p === 'game_over') showSettlementFirst.value = true
  },
  { immediate: true }
)

const open = computed({
  get: () => game.phase === 'game_over' && !ui.reviewDismissed,
  set: (v: boolean) => {
    if (!v) ui.reviewDismissed = true
  },
})

const wolfRoles = new Set(['wolf', 'wolf_king', 'white_wolf_king', 'wolf_beauty', 'masquerade'])

function markLabel(seatId: number) {
  const m = notebook.getEntry(seatId).mark
  return m ? NOTEBOOK_MARK_META[m].label : ''
}

function modelForSeat(seatId: number) {
  const idRow = game.review?.identities.find((r) => r.seat_id === seatId)
  return idRow?.model_used || ''
}

function claimForSeat(seatId: number) {
  const idRow = game.review?.identities.find((r) => r.seat_id === seatId)
  return idRow?.public_claim || ''
}

function roleArt(roleKey?: string | null) {
  return getRoleCardMeta(roleKey).artUrl
}

const notebookAccuracy = computed(() => {
  let marked = 0
  let hit = 0
  for (const s of game.seats) {
    const mk = notebook.getEntry(s.seat_id).mark
    if (!mk || !s.role) continue
    marked += 1
    const isWolf = wolfRoles.has(s.role)
    if ((mk === 'wolf' && isWolf) || ((mk === 'good' || mk === 'god' || mk === 'villager') && !isWolf)) {
      hit += 1
    }
  }
  if (!marked) return null
  return `${hit}/${marked}（${Math.round((hit / marked) * 100)}%）`
})
</script>

<template>
  <DialogRoot v-model:open="open">
    <DialogPortal>
      <DialogOverlay class="fixed inset-0 z-50 bg-black/55 backdrop-blur-sm" />
      <DialogContent
        class="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[51] w-[680px] max-w-[95vw] max-h-[88vh] overflow-y-auto ec-glass-strong rounded-[28px] p-6 outline-none space-y-4"
      >
        <div class="text-center">
          <span
            class="inline-block px-3 py-1 rounded-full text-xs font-semibold border border-[var(--accent-gold)]/35"
            :class="game.winner === 'good' ? 'bg-[var(--accent-emerald-soft)] text-[var(--accent-emerald)]' : 'bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)]'"
          >
            ✦ ASTRAL ARCHIVE · {{ showSettlementFirst && game.review?.highlights?.length ? '星轨个人结算' : '终局全知复盘' }}
          </span>
          <DialogTitle class="font-display text-2xl font-bold mt-2">
            {{ game.winner === 'good' ? '好人阵营获胜' : '狼人阵营获胜' }}
          </DialogTitle>
          <DialogDescription class="text-xs text-[var(--text-secondary)] mt-1">
            {{ game.winReason }}
            <span v-if="notebookAccuracy" class="ml-2 text-[var(--accent-gold)] font-semibold">
              · 标记命中率：{{ notebookAccuracy }}
            </span>
          </DialogDescription>
          <div class="hsr-divider mt-3" />
        </div>

        <StarRailSettlementCard
          v-if="showSettlementFirst && game.review?.highlights?.length"
          @open-review="showSettlementFirst = false"
        />

        <template v-else>
          <TabsRoot v-model="activeTab" class="space-y-3">
            <TabsList class="grid grid-cols-4 gap-1 p-1 rounded-full bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] text-xs">
              <TabsTrigger value="identities" class="py-1.5 rounded-full font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
                双卡揭晓
              </TabsTrigger>
              <TabsTrigger value="timeline" class="py-1.5 rounded-full font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
                夜行与时间线
              </TabsTrigger>
              <TabsTrigger value="decisions" class="py-1.5 rounded-full font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
                票型与AI思路
              </TabsTrigger>
              <TabsTrigger value="branches" class="py-1.5 rounded-full font-semibold text-[var(--text-muted)] data-[state=active]:bg-[var(--glass-surface-strong)] data-[state=active]:text-[var(--text-primary)] cursor-pointer">
                命运岔轨
              </TabsTrigger>
            </TabsList>

            <TabsContent value="identities">
              <div class="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <div
                  v-for="s in game.seats"
                  :key="`rev-${s.seat_id}`"
                  class="rounded-xl p-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] flex items-center gap-2.5 text-xs"
                >
                  <!-- Dual Mini Cards: Character Portrait + Light-Cone Role Card -->
                  <div class="flex items-center gap-1 shrink-0">
                    <div class="w-10 h-13 rounded-lg overflow-hidden border border-[var(--glass-border)] bg-[#0b0e18]">
                      <CharacterPortrait :character-id="s.character_id" size="sm" />
                    </div>
                    <button
                      v-if="s.role"
                      type="button"
                      class="w-9 h-13 rounded-lg overflow-hidden border border-[var(--accent-gold)]/55 bg-[#0b0e18] cursor-pointer hover:scale-105 transition-transform"
                      title="点击查看 3D 光锥卡面"
                      @click="ui.previewRoleKey = s.role; ui.roleCardViewerOpen = true"
                    >
                      <img v-if="roleArt(s.role)" :src="roleArt(s.role)!" :alt="s.role_name || ''" class="w-full h-full object-cover object-top" />
                    </button>
                  </div>
                  <div class="flex-1 min-w-0 space-y-0.5">
                    <div class="flex items-center justify-between gap-1">
                      <span class="truncate">
                        <strong class="tabular-nums">{{ s.seat_id }}号</strong> {{ s.name }}
                        <span v-if="markLabel(s.seat_id)" class="ml-1 text-[10px] text-[var(--accent-gold)]">[{{ markLabel(s.seat_id) }}]</span>
                      </span>
                      <span
                        class="px-1.5 py-0.5 rounded-full text-[10px] font-semibold shrink-0"
                        :class="s.role && wolfRoles.has(s.role) ? 'bg-[var(--accent-crimson-soft)] text-[var(--accent-crimson)]' : 'bg-[var(--accent-emerald-soft)] text-[var(--accent-emerald)]'"
                      >
                        {{ s.role_name }}
                      </span>
                    </div>
                    <div class="flex items-center justify-between text-[10px] text-[var(--text-muted)]">
                      <span>自称：{{ claimForSeat(s.seat_id) || '无' }}</span>
                      <span>{{ modelForSeat(s.seat_id) }}</span>
                    </div>
                  </div>
                </div>
              </div>
            </TabsContent>

            <TabsContent value="timeline" class="space-y-3">
              <div v-if="game.review?.night_actions?.length" class="space-y-1.5">
                <div class="text-xs font-semibold text-[var(--text-muted)]">每夜真实行动</div>
                <div
                  v-for="na in game.review.night_actions"
                  :key="`na-${na.night_id}`"
                  class="rounded-lg px-3 py-1.5 bg-[var(--glass-surface-subtle)] text-xs text-[var(--text-secondary)]"
                >
                  <strong class="text-[var(--accent-gold)] tabular-nums">D{{ na.night_id }}</strong>
                  狼刀 {{ na.wolf_target || '空' }} · 守 {{ na.guard_target || '空' }} · 救 {{ na.witch_save || '无' }} · 毒 {{ na.witch_poison || '无' }}
                  <span v-if="na.dream_target"> · 梦 {{ na.dream_target }}</span>
                  <span v-if="na.charm_target"> · 魅 {{ na.charm_target }}</span>
                  <span v-if="na.dance_pool?.length"> · 舞池 {{ na.dance_pool.join(',') }}号</span>
                  <span v-if="na.mask_target"> · 假面 {{ na.mask_target }}号</span>
                  · 出局 {{ na.deaths.length ? na.deaths.join(',') + '号' : '平安夜' }}
                </div>
              </div>

              <div v-if="game.timeline.length" class="space-y-1.5 max-h-[220px] overflow-y-auto">
                <div class="text-xs font-semibold text-[var(--text-muted)]">关键事件时间线</div>
                <div
                  v-for="(ev, idx) in game.timeline"
                  :key="idx"
                  class="rounded-lg px-3 py-1.5 bg-[var(--glass-surface-subtle)] text-xs flex items-start gap-2"
                >
                  <span class="text-[10px] font-bold tabular-nums text-[var(--accent-gold)] shrink-0">D{{ ev.day }}</span>
                  <span class="font-semibold text-[var(--text-primary)] shrink-0">{{ ev.title }}</span>
                  <span class="text-[var(--text-secondary)]">{{ ev.detail }}</span>
                </div>
              </div>
            </TabsContent>

            <TabsContent value="decisions" class="space-y-3 max-h-[280px] overflow-y-auto">
              <div v-if="game.review?.belief_stats" class="text-[11px] px-3 py-1.5 rounded-xl bg-[var(--glass-surface-subtle)] text-[var(--text-secondary)]">
                AI 立场演化：共改变 {{ game.review.belief_stats.total_shifts }} 次，其中无证据大幅改口 {{ game.review.belief_stats.unjustified_shifts }} 次。
              </div>
              <div v-if="game.review?.vote_history?.length" class="space-y-1.5">
                <div class="text-xs font-semibold text-[var(--text-muted)]">历史票型</div>
                <div
                  v-for="(vh, idx) in game.review.vote_history"
                  :key="`vh-${idx}`"
                  class="rounded-lg px-3 py-1.5 bg-[var(--glass-surface-subtle)] text-xs"
                >
                  <strong class="text-[var(--accent-gold)]">D{{ vh.day }} {{ vh.title }}</strong>：
                  <span class="text-[var(--text-secondary)]">
                    {{ vh.rows.map((r) => `${r.target}号(${r.score}票←${r.voters.join(',')})`).join('；') || '无人投票' }}
                  </span>
                </div>
              </div>

              <div v-if="game.review?.ai_decisions?.length" class="space-y-1.5">
                <div class="text-xs font-semibold text-[var(--text-muted)]">AI 私有决策理由（局后公开）</div>
                <div
                  v-for="(dec, idx) in game.review.ai_decisions.slice(-40)"
                  :key="`dec-${idx}`"
                  class="rounded-lg px-3 py-1.5 bg-[var(--glass-surface-subtle)] text-[11px] flex flex-col gap-0.5"
                >
                  <div class="flex items-center justify-between">
                    <span><strong>D{{ dec.day }} {{ dec.seat_id }}号</strong> · {{ dec.purpose }} → {{ dec.target ?? '跳过' }}</span>
                    <span class="text-[var(--text-muted)] tabular-nums">{{ Math.round(dec.confidence * 100) }}%</span>
                  </div>
                  <div class="text-[var(--text-secondary)]">{{ dec.reason }}</div>
                </div>
              </div>
              <div v-else class="text-xs text-[var(--text-muted)] text-center py-6">暂无 AI 决策记录</div>
            </TabsContent>

            <TabsContent value="branches" class="space-y-2 max-h-[260px] overflow-y-auto">
              <div class="text-[11px] text-[var(--text-muted)]">
                单人局关键决策前自动保存检查点，可开启独立平行分支重新推演（不泄露后续原局信息）。
              </div>
              <div v-if="!game.checkpoints.length" class="text-xs text-[var(--text-muted)] text-center py-6">
                本局暂无可用的命运岔轨节点
              </div>
              <div
                v-for="cp in game.checkpoints"
                :key="cp.id"
                class="rounded-xl px-3 py-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)] flex items-center justify-between gap-2 text-xs"
              >
                <div class="flex items-center gap-2 min-w-0">
                  <GitBranch class="w-3.5 h-3.5 text-[var(--accent-gold)] shrink-0" />
                  <span class="truncate">{{ cp.label }}</span>
                </div>
                <button
                  type="button"
                  class="px-3 py-1 rounded-full text-[11px] font-bold bg-[var(--accent-gold)] text-[#101522] shrink-0 cursor-pointer"
                  @click="game.startBranchReplay(cp.id)"
                >
                  分支推演
                </button>
              </div>
            </TabsContent>
          </TabsRoot>
        </template>

        <div class="flex items-center justify-between gap-2 pt-2 flex-wrap">
          <div class="flex items-center gap-1.5">
            <button
              v-if="game.review?.highlights?.length && !showSettlementFirst"
              type="button"
              class="px-3 py-1.5 rounded-full text-xs border border-[var(--accent-gold)]/50 text-[var(--accent-gold)] cursor-pointer"
              @click="showSettlementFirst = true"
            >
              返回星轨结算
            </button>
            <button
              v-if="!game.isDemoMode"
              type="button"
              class="px-3 py-1.5 rounded-full text-xs border border-[var(--glass-border-strong)] cursor-pointer hover:bg-[var(--glass-surface-subtle)]"
              @click="game.exportReplay('full', 'markdown')"
            >
              导出 Markdown
            </button>
            <button
              v-if="!game.isDemoMode"
              type="button"
              class="px-3 py-1.5 rounded-full text-xs border border-[var(--glass-border-strong)] cursor-pointer hover:bg-[var(--glass-surface-subtle)]"
              @click="game.exportReplay('full', 'json')"
            >
              导出 JSON
            </button>
          </div>
          <div class="flex items-center gap-2">
            <button
              type="button"
              class="px-4 py-2 rounded-full text-xs border border-[var(--glass-border-strong)] cursor-pointer"
              @click="ui.reviewDismissed = true"
            >
              查看聊天记录
            </button>
            <button
              v-if="game.isHost"
              type="button"
              class="px-4 py-2 rounded-full text-xs font-bold bg-[var(--accent-gold)] text-[#101522] cursor-pointer"
              @click="game.postRoomAction('/reset')"
            >
              再来一局
            </button>
          </div>
        </div>
      </DialogContent>
    </DialogPortal>
  </DialogRoot>
</template>
