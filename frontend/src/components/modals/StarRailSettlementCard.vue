<script setup lang="ts">
import { computed } from 'vue'
import { Download, ArrowRight } from 'lucide-vue-next'
import { getRoleCardMeta } from '../../data/roleCards'
import { getCharacterStyle } from '../../data/characters'
import { useGameStore } from '../../stores/gameStore'
import { useUiStore } from '../../stores/uiStore'
import CharacterPortrait from '../stage/CharacterPortrait.vue'

const emit = defineEmits<{
  (e: 'openReview'): void
}>()

const game = useGameStore()
const ui = useUiStore()

const myHighlight = computed(() => {
  const list = game.review?.highlights ?? []
  if (game.mySeatId !== null) {
    return list.find((h) => h.seat_id === game.mySeatId) ?? list[0] ?? null
  }
  return list[0] ?? null
})

const cardMeta = computed(() => getRoleCardMeta(myHighlight.value?.role || game.myRole?.key))
const chMeta = computed(() => getCharacterStyle(myHighlight.value?.character_id))
const isWin = computed(() => {
  if (!myHighlight.value || !game.winner) return false
  const isWolf = ['wolf', 'wolf_king', 'white_wolf_king', 'wolf_beauty', 'masquerade'].includes(myHighlight.value.role || '')
  return (game.winner === 'wolf' && isWolf) || (game.winner === 'good' && !isWolf)
})

function exportCardPng() {
  if (!myHighlight.value) return
  const h = myHighlight.value
  const canvas = document.createElement('canvas')
  canvas.width = 720
  canvas.height = 420
  const ctx = canvas.getContext('2d')
  if (!ctx) return
  const grad = ctx.createLinearGradient(0, 0, 720, 420)
  grad.addColorStop(0, '#0b0e18')
  grad.addColorStop(0.55, '#151b32')
  grad.addColorStop(1, '#090b12')
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, 720, 420)

  ctx.strokeStyle = 'rgba(232, 199, 123, 0.65)'
  ctx.lineWidth = 3
  ctx.strokeRect(18, 18, 684, 384)

  ctx.fillStyle = '#e8c77b'
  ctx.font = 'bold 16px sans-serif'
  ctx.fillText('ASTRAL COUNCIL · 星轨结算战报', 44, 58)

  ctx.fillStyle = '#f3f1ea'
  ctx.font = 'bold 34px sans-serif'
  ctx.fillText(`${String(h.seat_id).padStart(2, '0')} · ${h.name}`, 44, 114)

  ctx.fillStyle = '#72d5ff'
  ctx.font = 'bold 20px sans-serif'
  ctx.fillText(`真实身份：${h.role_name}   ｜   称号：${h.title}`, 44, 152)

  ctx.fillStyle = isWin.value ? '#6be0b8' : '#ef6f7a'
  ctx.font = 'bold 22px sans-serif'
  ctx.fillText(isWin.value ? '阵营胜利' : '虽败犹荣', 44, 194)

  ctx.fillStyle = '#d4d8e2'
  ctx.font = '18px sans-serif'
  ctx.fillText(`投狼命中：${h.wolf_vote_hits}/${h.wolf_vote_total}    关键票：${h.decisive_votes}    评分：${h.score}`, 44, 248)
  ctx.fillText(`存活至：第 ${h.survived_days} 天    房间：${game.roomCode}`, 44, 282)

  ctx.fillStyle = '#e8c77b'
  ctx.font = '17px sans-serif'
  ctx.fillText(`名场面：${h.highlight.slice(0, 34)}`, 44, 336)

  ctx.fillStyle = 'rgba(243,241,234,0.45)'
  ctx.font = '13px sans-serif'
  ctx.fillText('注：本战报已自动脱敏，不含 API 密钥或私人笔记', 44, 380)

  const link = document.createElement('a')
  link.download = `astral_settlement_${game.roomCode}_${h.seat_id}.png`
  link.href = canvas.toDataURL('image/png')
  link.click()
  ui.showToast('已导出星轨结算战报图')
}
</script>

<template>
  <div v-if="myHighlight" class="space-y-4">
    <div class="rounded-2xl p-4 bg-[#0b0e18]/70 border border-[var(--accent-gold)]/55 flex flex-col sm:flex-row items-center gap-4">
      <!-- Dual mini card: Character Portrait + Light-Cone Role Card -->
      <div class="flex items-center gap-2 shrink-0">
        <div class="w-24 h-32 rounded-xl overflow-hidden border border-[var(--accent-gold)]/50 bg-[#0b0e18]">
          <CharacterPortrait :character-id="myHighlight.character_id" size="bust" />
        </div>
        <button
          type="button"
          class="relative w-20 h-32 rounded-xl overflow-hidden border border-[var(--accent-gold)]/65 bg-[#0b0e18] cursor-pointer hover:scale-[1.03] transition-transform"
          title="点击查看 3D 光锥底牌"
          @click="ui.previewRoleKey = myHighlight.role || 'villager'; ui.roleCardViewerOpen = true"
        >
          <img
            v-if="cardMeta.artUrl"
            :src="cardMeta.artUrl"
            :alt="cardMeta.roleName"
            class="w-full h-full object-cover object-top"
          />
          <div class="absolute inset-x-0 bottom-0 px-1 py-0.5 bg-gradient-to-t from-black/90 to-transparent text-[9px] text-[var(--accent-gold)] font-bold text-center">
            {{ myHighlight.role_name }}
          </div>
        </button>
      </div>

      <div class="flex-1 min-w-0 space-y-2 text-center sm:text-left">
        <div class="flex items-center justify-center sm:justify-start gap-2 flex-wrap">
          <span class="font-display text-xl font-bold">{{ String(myHighlight.seat_id).padStart(2, '0') }} · {{ myHighlight.name }}</span>
          <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[var(--accent-gold-soft)] text-[var(--accent-gold)] border border-[var(--accent-gold)]/45">
            {{ myHighlight.title }}
          </span>
        </div>
        <div class="text-xs text-[var(--text-secondary)]">
          {{ chMeta.title }} · <strong :class="isWin ? 'text-[var(--accent-emerald)]' : 'text-[var(--accent-crimson)]'">{{ isWin ? '阵营胜利' : '虽败犹荣' }}</strong>
        </div>
        <div class="grid grid-cols-3 gap-2 text-center pt-1">
          <div class="rounded-xl py-1.5 px-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
            <div class="text-sm font-bold tabular-nums text-[var(--accent-gold)]">{{ myHighlight.wolf_vote_hits }}/{{ myHighlight.wolf_vote_total }}</div>
            <div class="text-[10px] text-[var(--text-muted)]">投狼命中</div>
          </div>
          <div class="rounded-xl py-1.5 px-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
            <div class="text-sm font-bold tabular-nums text-[var(--accent-ice)]">{{ myHighlight.decisive_votes }}</div>
            <div class="text-[10px] text-[var(--text-muted)]">关键票数</div>
          </div>
          <div class="rounded-xl py-1.5 px-2 bg-[var(--glass-surface-subtle)] border border-[var(--glass-border)]">
            <div class="text-sm font-bold tabular-nums text-[var(--accent-emerald)]">{{ myHighlight.score }}</div>
            <div class="text-[10px] text-[var(--text-muted)]">星轨评分</div>
          </div>
        </div>
        <div class="text-xs text-[var(--text-primary)] bg-[var(--glass-surface-subtle)] rounded-xl px-3 py-1.5 border-l-2 border-[var(--accent-gold)]">
          名场面：{{ myHighlight.highlight }}
        </div>
      </div>
    </div>

    <div class="flex items-center justify-between gap-2 flex-wrap">
      <button
        type="button"
        class="px-3.5 py-1.5 rounded-full text-xs border border-[var(--glass-border-strong)] flex items-center gap-1.5 cursor-pointer hover:bg-[var(--glass-surface-subtle)]"
        @click="exportCardPng"
      >
        <Download class="w-3.5 h-3.5" /> 保存战报图
      </button>
      <button
        type="button"
        class="px-4 py-1.5 rounded-full text-xs font-bold hsr-btn-gold flex items-center gap-1 cursor-pointer"
        @click="emit('openReview')"
      >
        进入完整复盘 <ArrowRight class="w-3.5 h-3.5" />
      </button>
    </div>
  </div>
</template>
