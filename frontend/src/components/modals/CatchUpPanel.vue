<script setup lang="ts">
import { X, Sparkles } from 'lucide-vue-next'
import { useUiStore } from '../../stores/uiStore'

const ui = useUiStore()

function openLog() {
  ui.activeDrawerTab = 'log'
  ui.drawerOpen = true
  ui.catchUpSummary = null
}
</script>

<template>
  <div
    v-if="ui.catchUpSummary"
    class="fixed top-[148px] left-1/2 -translate-x-1/2 z-[48] w-[380px] max-w-[92vw] ec-glass-strong rounded-2xl p-4 border border-[var(--accent-gold)]/50 space-y-2.5"
  >
    <div class="flex items-center justify-between gap-2">
      <div class="flex items-center gap-1.5 text-xs font-bold text-[var(--accent-gold)]">
        <Sparkles class="w-3.5 h-3.5" />
        <span>离开期间摘要 · 第 {{ ui.catchUpSummary.day }} 天（{{ ui.catchUpSummary.count }} 条）</span>
      </div>
      <button
        type="button"
        class="w-6 h-6 rounded-full grid place-items-center text-[var(--text-muted)] hover:text-[var(--text-primary)] cursor-pointer"
        @click="ui.catchUpSummary = null"
      >
        <X class="w-3.5 h-3.5" />
      </button>
    </div>
    <ul class="space-y-1 text-xs text-[var(--text-primary)] leading-relaxed">
      <li v-for="(item, idx) in ui.catchUpSummary.items" :key="idx" class="flex items-start gap-1.5">
        <span class="text-[var(--accent-ice)] shrink-0">◇</span>
        <span class="line-clamp-2">{{ item }}</span>
      </li>
    </ul>
    <div class="flex items-center justify-end gap-2 pt-1">
      <button
        type="button"
        class="px-3 py-1 rounded-full text-[11px] border border-[var(--glass-border-strong)] cursor-pointer hover:bg-[var(--glass-surface-subtle)]"
        @click="openLog"
      >
        展开档案
      </button>
      <button
        type="button"
        class="px-3 py-1 rounded-full text-[11px] font-bold bg-[var(--accent-gold)] text-[#101522] cursor-pointer"
        @click="ui.catchUpSummary = null"
      >
        继续议会
      </button>
    </div>
  </div>
</template>
