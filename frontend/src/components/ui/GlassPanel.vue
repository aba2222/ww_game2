<script setup lang="ts">
defineProps<{
  strong?: boolean
  rounded?: string
}>()
</script>

<template>
  <div
    :class="[
      strong ? 'ec-glass-strong' : 'ec-glass',
      rounded || 'rounded-3xl',
    ]"
  >
    <slot />
  </div>
</template>
