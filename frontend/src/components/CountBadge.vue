<script setup lang="ts">
/**
 * 任务数量徽标：统一「总任务数 · 待办数」的写法，项目卡与分组卡共用
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    total: number
    pending: number
    size?: 'sm' | 'md'
  }>(),
  { size: 'md' },
)

const allDone = computed(() => props.total > 0 && props.pending === 0)
</script>

<template>
  <span class="count-badge" :class="[size, { 'all-done': allDone }]">
    <template v-if="total === 0">
      <span class="empty">暂无任务</span>
    </template>
    <template v-else>
      <span class="total">{{ total }} 项</span>
      <span class="dot">·</span>
      <span class="pending">{{ allDone ? '全部完成' : `待办 ${pending}` }}</span>
    </template>
  </span>
</template>

<style scoped>
.count-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.28rem;
  color: #7a8494;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.count-badge.md {
  font-size: 0.82rem;
}
.count-badge.sm {
  font-size: 0.75rem;
}
.count-badge .total {
  font-weight: 600;
  color: #45505f;
}
.count-badge .pending {
  color: #b4661f;
  font-weight: 500;
}
.count-badge.all-done .pending {
  color: #2f8a5b;
}
.count-badge .dot {
  color: #c3c9d2;
}
.count-badge .empty {
  color: #a9b1bd;
}
</style>
