<script setup lang="ts">
/**
 * 通用头像：有图片显示图片，没有（或加载失败）就用名字首字 + 稳定配色兜底
 */
import { computed, ref, watch } from 'vue'
import { withBase } from '../api/client'

const props = withDefaults(
  defineProps<{
    /** 展示名，用来取首字 */
    name?: string | null
    /** 头像相对路径，如 /uploads/xxx.jpg */
    src?: string | null
    /** 用于稳定取色的用户 id，缺省时用名字 */
    userId?: number | null
    size?: number
    /** 是否显示白色描边（多头像重叠时更清楚） */
    ring?: boolean
  }>(),
  { name: '', src: null, userId: null, size: 32, ring: true },
)

const failed = ref(false)
watch(
  () => props.src,
  () => {
    failed.value = false
  },
)

const initial = computed(() => {
  const name = (props.name || '').trim()
  if (!name) return '?'
  return name.slice(0, 1).toUpperCase()
})

const PALETTE = [
  { bg: '#e8f0fe', fg: '#2f6fbf' },
  { bg: '#e6f6ec', fg: '#2f8a5b' },
  { bg: '#fdf0e3', fg: '#b46a1f' },
  { bg: '#f3e9fb', fg: '#7a4bb5' },
  { bg: '#fdeaea', fg: '#c04545' },
  { bg: '#e5f4f7', fg: '#2b7f92' },
]

const color = computed(() => {
  const key = String(props.userId ?? props.name ?? '')
  let hash = 0
  for (let i = 0; i < key.length; i += 1) {
    hash = (hash * 31 + key.charCodeAt(i)) >>> 0
  }
  return PALETTE[hash % PALETTE.length]
})

const showImage = computed(() => Boolean(props.src) && !failed.value)
const fontSize = computed(() => `${Math.max(11, Math.round(props.size * 0.42))}px`)
</script>

<template>
  <span
    class="user-avatar"
    :class="{ 'has-ring': ring }"
    :style="{ width: `${size}px`, height: `${size}px`, fontSize }"
  >
    <img
      v-if="showImage"
      :src="withBase(src as string)"
      :alt="name || '头像'"
      @error="failed = true"
    />
    <span v-else class="fallback" :style="{ background: color.bg, color: color.fg }">
      {{ initial }}
    </span>
  </span>
</template>

<style scoped>
.user-avatar {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  overflow: hidden;
  flex-shrink: 0;
  background: #f1f3f6;
  user-select: none;
}
.user-avatar.has-ring {
  box-shadow: 0 0 0 2px #fff;
}
.user-avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.fallback {
  width: 100%;
  height: 100%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-weight: 600;
  line-height: 1;
}
</style>
