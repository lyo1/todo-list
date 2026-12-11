<script setup lang="ts">
/**
 * 协作成员头像堆叠
 *  - 按容器实际宽度决定能摆几个头像，放不下的收进「+N」
 *  - 悬浮/聚焦头像显示资料卡，点击固定资料卡（便于触屏与键盘）
 *  - 悬浮「+N」显示剩余成员列表
 *  - 自己固定排第一，其余按 所有者 → 管理员 → 读写 → 只读 排序
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import UserAvatar from './UserAvatar.vue'
import UserProfileCard from './UserProfileCard.vue'
import { ROLE_LABELS, type MemberBrief } from '../api/projects'

const ROLE_RANK: Record<string, number> = { owner: 3, admin: 2, editor: 1, viewer: 0 }

const props = withDefaults(
  defineProps<{
    members: MemberBrief[]
    currentUserId?: number | null
    size?: number
    /** 最多摆几个头像（含 +N） */
    maxCount?: number
    /** 项目卡预览模式：只悬浮展示资料，不拦截点击 */
    interactive?: boolean
    /** 项目实际成员总数；members 只是预览子集时用它算 +N */
    totalCount?: number | null
  }>(),
  { currentUserId: null, size: 32, maxCount: 6, interactive: true, totalCount: null },
)

interface ActiveCard {
  member: MemberBrief
  left: number
  top: number
}

const CARD_WIDTH = 236
const CARD_HEIGHT = 136

// ---- 排序：自己优先，其次按角色等级 ----
const sorted = computed(() => {
  return [...props.members].sort((a, b) => {
    if (a.user_id === props.currentUserId) return -1
    if (b.user_id === props.currentUserId) return 1
    const rank = (ROLE_RANK[b.role] ?? 0) - (ROLE_RANK[a.role] ?? 0)
    if (rank !== 0) return rank
    return a.user_id - b.user_id
  })
})

// ---- 容器宽度 → 可显示数量 ----
const slot = ref<HTMLElement | null>(null)
const slotWidth = ref(0)
/** 是否已经量到过真实宽度：没量到之前先按上限显示，量到 0 就按「没空间」处理 */
const measured = ref(false)
let observer: ResizeObserver | null = null

function applyWidth(width: number) {
  slotWidth.value = Math.max(0, width)
  measured.value = true
}

onMounted(() => {
  const el = slot.value
  if (!el) return
  applyWidth(el.clientWidth)
  if (typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver((entries) => {
      applyWidth(entries[0]?.contentRect.width ?? el.clientWidth)
    })
    observer.observe(el)
  }
})

onBeforeUnmount(() => {
  observer?.disconnect()
  clearTimers()
  if (typeof document !== 'undefined') {
    document.removeEventListener('mousedown', onDocPointerDown)
    document.removeEventListener('keydown', onKeydown)
  }
})

const overlap = computed(() => Math.round(props.size * 0.26))
const step = computed(() => Math.max(1, props.size - overlap.value))

const capacity = computed(() => {
  if (!measured.value) return props.maxCount
  const raw = Math.floor((slotWidth.value - props.size) / step.value) + 1
  return Math.max(1, Math.min(props.maxCount, raw))
})

/** 总人数：预览场景下 members 可能只是前几个，用 totalCount 补足 */
const totalMembers = computed(() => props.totalCount ?? sorted.value.length)

const visible = computed(() => {
  const total = props.members.length
  if (total === 0) return []
  if (totalMembers.value <= capacity.value) return sorted.value
  return sorted.value.slice(0, Math.max(1, capacity.value - 1))
})

/** +N 里的人数（可能包含未下发资料的成员） */
const moreCount = computed(() => Math.max(0, totalMembers.value - visible.value.length))
const hidden = computed(() => sorted.value.slice(visible.value.length))

// ---- 资料卡 / 更多列表 ----
const hovered = ref<ActiveCard | null>(null)
const pinned = ref<ActiveCard | null>(null)
const active = computed(() => pinned.value ?? hovered.value)

const moreOpen = ref(false)
const morePinned = ref(false)
const morePos = ref({ left: 0, top: 0 })
const moreWidth = 248
const moreHeight = 320

let openTimer: number | undefined
let closeTimer: number | undefined
let moreOpenTimer: number | undefined
let moreCloseTimer: number | undefined

function clearTimers() {
  window.clearTimeout(openTimer)
  window.clearTimeout(closeTimer)
  window.clearTimeout(moreOpenTimer)
  window.clearTimeout(moreCloseTimer)
}

function anchorPosition(el: HTMLElement, width: number, height: number) {
  const rect = el.getBoundingClientRect()
  const maxLeft = window.innerWidth - width - 8
  const left = Math.min(Math.max(8, rect.left + rect.width / 2 - width / 2), Math.max(8, maxLeft))
  let top = rect.bottom + 8
  if (top + height > window.innerHeight - 8) {
    top = Math.max(8, rect.top - height - 8)
  }
  return { left, top }
}

function openCard(el: HTMLElement, member: MemberBrief) {
  hovered.value = { member, ...anchorPosition(el, CARD_WIDTH, CARD_HEIGHT) }
}

function onAvatarEnter(event: Event, member: MemberBrief) {
  if (pinned.value) return
  window.clearTimeout(openTimer)
  window.clearTimeout(closeTimer)
  const el = event.currentTarget as HTMLElement
  openTimer = window.setTimeout(() => openCard(el, member), 120)
}

function onAvatarLeave() {
  window.clearTimeout(openTimer)
  window.clearTimeout(closeTimer)
  closeTimer = window.setTimeout(() => {
    hovered.value = null
  }, 160)
}

function keepCardOpen() {
  window.clearTimeout(closeTimer)
}

function onAvatarClick(event: MouseEvent, member: MemberBrief) {
  if (!props.interactive) return
  event.stopPropagation()
  const el = event.currentTarget as HTMLElement
  if (pinned.value?.member.user_id === member.user_id) {
    pinned.value = null
    return
  }
  pinned.value = { member, ...anchorPosition(el, CARD_WIDTH, CARD_HEIGHT) }
  hovered.value = null
}

function onMoreEnter(event: Event) {
  if (morePinned.value) return
  window.clearTimeout(moreOpenTimer)
  window.clearTimeout(moreCloseTimer)
  const el = event.currentTarget as HTMLElement
  moreOpenTimer = window.setTimeout(() => {
    morePos.value = anchorPosition(el, moreWidth, moreHeight)
    moreOpen.value = true
  }, 120)
}

function onMoreLeave() {
  window.clearTimeout(moreOpenTimer)
  window.clearTimeout(moreCloseTimer)
  moreCloseTimer = window.setTimeout(() => {
    if (!morePinned.value) moreOpen.value = false
  }, 160)
}

function keepMoreOpen() {
  window.clearTimeout(moreCloseTimer)
}

function onMoreClick(event: MouseEvent) {
  event.stopPropagation()
  const el = event.currentTarget as HTMLElement
  morePinned.value = !morePinned.value
  if (morePinned.value) {
    morePos.value = anchorPosition(el, moreWidth, moreHeight)
    moreOpen.value = true
  } else {
    moreOpen.value = false
  }
}

function pinFromMore(event: MouseEvent, member: MemberBrief) {
  event.stopPropagation()
  const el = event.currentTarget as HTMLElement
  pinned.value = { member, ...anchorPosition(el, CARD_WIDTH, CARD_HEIGHT) }
  morePinned.value = false
  moreOpen.value = false
}

function onDocPointerDown(event: MouseEvent) {
  const target = event.target as HTMLElement | null
  if (!target) return
  if (target.closest('.member-pop') || target.closest('.member-more-pop')) return
  if (target.closest('.member-stack')) {
    if (!target.closest('.more-slot')) {
      morePinned.value = false
      moreOpen.value = false
    }
    return
  }
  pinned.value = null
  morePinned.value = false
  moreOpen.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.key !== 'Escape') return
  pinned.value = null
  hovered.value = null
  morePinned.value = false
  moreOpen.value = false
}

onMounted(() => {
  document.addEventListener('mousedown', onDocPointerDown)
  document.addEventListener('keydown', onKeydown)
})

defineExpose({ closeAll: onKeydown })
</script>

<template>
  <div
    ref="slot"
    class="member-stack"
    :class="{ preview: !interactive }"
    :style="{ '--overlap': `-${overlap}px` }"
  >
    <button
      v-for="m in visible"
      :key="m.user_id"
      type="button"
      class="member-slot"
      :aria-label="`${m.nickname || m.username}（${ROLE_LABELS[m.role]}）`"
      @mouseenter="onAvatarEnter($event, m)"
      @mouseleave="onAvatarLeave"
      @focus="onAvatarEnter($event, m)"
      @blur="onAvatarLeave"
      @click="onAvatarClick($event, m)"
    >
      <UserAvatar
        :name="m.nickname || m.username"
        :src="m.avatar_url"
        :user-id="m.user_id"
        :size="size"
      />
    </button>

    <button
      v-if="moreCount"
      type="button"
      class="member-slot more-slot"
      :aria-label="`还有 ${moreCount} 位成员`"
      @mouseenter="onMoreEnter"
      @mouseleave="onMoreLeave"
      @focus="onMoreEnter"
      @blur="onMoreLeave"
      @click="onMoreClick"
    >
      +{{ moreCount }}
    </button>
  </div>

  <Teleport to="body">
    <div
      v-if="active"
      class="member-pop"
      :style="{ left: `${active.left}px`, top: `${active.top}px` }"
      @mouseenter="keepCardOpen"
      @mouseleave="onAvatarLeave"
    >
      <UserProfileCard :member="active.member" :self="active.member.user_id === currentUserId" />
    </div>

    <div
      v-if="moreOpen && moreCount"
      class="member-more-pop"
      :style="{ left: `${morePos.left}px`, top: `${morePos.top}px` }"
      @mouseenter="keepMoreOpen"
      @mouseleave="onMoreLeave"
    >
      <div class="more-title">还有 {{ moreCount }} 位成员</div>
      <ul class="more-list">
        <li v-for="m in hidden" :key="m.user_id">
          <button type="button" class="more-row" @click="pinFromMore($event, m)">
            <UserAvatar
              :name="m.nickname || m.username"
              :src="m.avatar_url"
              :user-id="m.user_id"
              :size="28"
              :ring="false"
            />
            <span class="more-name">{{ m.nickname || m.username }}</span>
            <span class="more-role" :class="`role-${m.role}`">{{ ROLE_LABELS[m.role] }}</span>
          </button>
        </li>
        <li v-if="moreCount > hidden.length" class="more-hint">
          另有 {{ moreCount - hidden.length }} 位成员，进入项目查看
        </li>
      </ul>
    </div>
  </Teleport>
</template>

<style scoped>
.member-stack {
  display: inline-flex;
  align-items: center;
  min-width: 0;
  overflow: hidden;
  padding: 2px 2px 2px 0;
}
.member-slot {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0;
  border: 0;
  background: none;
  border-radius: 50%;
  flex-shrink: 0;
  cursor: pointer;
  transition: transform 0.15s ease;
}
.member-slot + .member-slot {
  margin-left: var(--overlap);
}
.member-slot:hover,
.member-slot:focus-visible {
  z-index: 3;
  transform: translateY(-2px);
  outline: none;
}
.member-stack.preview .member-slot {
  cursor: default;
}
.member-stack.preview .member-slot:hover {
  transform: none;
}
.more-slot {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: #eef2f7;
  color: #55627a;
  font-size: 0.72rem;
  font-weight: 600;
  box-shadow: 0 0 0 2px #fff;
  font-variant-numeric: tabular-nums;
}
.more-slot:hover {
  background: #e3e9f2;
}
.member-pop {
  position: fixed;
  z-index: 2100;
  width: 236px;
  background: #fff;
  border: 1px solid #e8ecf2;
  border-radius: 12px;
  box-shadow: 0 10px 28px rgba(31, 45, 61, 0.16);
}
.member-more-pop {
  position: fixed;
  z-index: 2100;
  width: 248px;
  background: #fff;
  border: 1px solid #e8ecf2;
  border-radius: 12px;
  box-shadow: 0 10px 28px rgba(31, 45, 61, 0.16);
  padding: 0.55rem 0 0.4rem;
}
.more-title {
  font-size: 0.74rem;
  color: #939cab;
  padding: 0 0.75rem 0.4rem;
}
.more-list {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: 264px;
  overflow-y: auto;
}
.more-row {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding: 0.35rem 0.75rem;
  border: 0;
  background: none;
  cursor: pointer;
  text-align: left;
}
.more-row:hover {
  background: #f6f8fb;
}
.more-name {
  flex: 1;
  min-width: 0;
  font-size: 0.82rem;
  color: #3c4655;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.more-role {
  font-size: 0.68rem;
  color: #7a8494;
  flex-shrink: 0;
}
.more-hint {
  padding: 0.4rem 0.75rem 0.2rem;
  font-size: 0.72rem;
  color: #a3acb9;
}
</style>
