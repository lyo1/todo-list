<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    open: boolean
    title?: string
    message?: string
    detail?: string
    confirmText?: string
    cancelText?: string
    tone?: 'danger' | 'primary'
  }>(),
  {
    title: '确认操作',
    message: '',
    detail: '',
    confirmText: '确认',
    cancelText: '取消',
    tone: 'danger',
  },
)

const emit = defineEmits<{ confirm: []; cancel: [] }>()

const cancelBtn = ref<HTMLButtonElement | null>(null)
let prevOverflow = ''

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape') {
    e.preventDefault()
    e.stopPropagation()
    emit('cancel')
  }
}

function lockScroll(lock: boolean) {
  if (lock) {
    prevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
  } else {
    document.body.style.overflow = prevOverflow
  }
}

watch(
  () => props.open,
  async (open) => {
    if (open) {
      window.addEventListener('keydown', onKeydown, true)
      lockScroll(true)
      await nextTick()
      cancelBtn.value?.focus()
    } else {
      window.removeEventListener('keydown', onKeydown, true)
      lockScroll(false)
    }
  },
)

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown, true)
  lockScroll(false)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="cd">
      <div v-if="open" class="cd-overlay" @click.self="emit('cancel')">
        <div class="cd-card" role="alertdialog" aria-modal="true" :aria-label="title">
          <span class="cd-icon" :class="`cd-icon-${tone}`">
            <svg
              v-if="tone === 'danger'"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true"
            >
              <path d="M3 6h18" />
              <path d="M8 6V4.5A1.5 1.5 0 0 1 9.5 3h5A1.5 1.5 0 0 1 16 4.5V6" />
              <path d="M18.5 6l-.9 13.1A1.5 1.5 0 0 1 16.1 20.5H7.9a1.5 1.5 0 0 1-1.5-1.4L5.5 6" />
              <path d="M10 10.5v5.5M14 10.5v5.5" />
            </svg>
            <svg
              v-else
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true"
            >
              <circle cx="12" cy="12" r="9" />
              <path d="M8.2 12.3l2.6 2.6 5-5.2" />
            </svg>
          </span>

          <h3 class="cd-title">{{ title }}</h3>
          <p v-if="message" class="cd-message">{{ message }}</p>
          <p v-if="detail" class="cd-detail">{{ detail }}</p>

          <div class="cd-actions">
            <button ref="cancelBtn" type="button" class="cd-btn cd-btn-ghost" @click="emit('cancel')">
              {{ cancelText }}
            </button>
            <button
              type="button"
              class="cd-btn"
              :class="tone === 'danger' ? 'cd-btn-danger' : 'cd-btn-primary'"
              @click="emit('confirm')"
            >
              {{ confirmText }}
            </button>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.cd-overlay {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1.25rem;
  background: rgba(15, 23, 42, 0.42);
  -webkit-backdrop-filter: blur(2px);
  backdrop-filter: blur(2px);
  animation: cd-overlay-in 0.16s ease-out;
}
.cd-card {
  width: 100%;
  max-width: 352px;
  box-sizing: border-box;
  padding: 1.5rem 1.4rem 1.15rem;
  background: #fff;
  border-radius: 18px;
  text-align: center;
  box-shadow:
    0 28px 64px -12px rgba(15, 23, 42, 0.38),
    0 8px 20px rgba(15, 23, 42, 0.12);
  animation: cd-card-in 0.2s cubic-bezier(0.2, 0.9, 0.3, 1.15);
}
.cd-icon {
  width: 56px;
  height: 56px;
  margin: 0 auto 0.85rem;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
}
.cd-icon svg {
  width: 26px;
  height: 26px;
}
.cd-icon-danger {
  background: #fdecea;
  color: #e74c3c;
}
.cd-icon-primary {
  background: #eaf2fd;
  color: #4a90d9;
}
.cd-title {
  margin: 0 0 0.45rem;
  font-size: 1.05rem;
  font-weight: 600;
  color: #1f2d3d;
}
.cd-message {
  margin: 0;
  font-size: 0.86rem;
  line-height: 1.62;
  color: #5b6774;
  word-break: break-word;
}
.cd-detail {
  margin: 0.7rem 0 0;
  padding: 0.5rem 0.7rem;
  border-radius: 9px;
  background: #f5f7fa;
  font-size: 0.76rem;
  line-height: 1.55;
  color: #8a94a1;
  text-align: left;
}
.cd-actions {
  display: flex;
  gap: 0.6rem;
  margin-top: 1.15rem;
}
.cd-btn {
  flex: 1;
  border: none;
  border-radius: 10px;
  padding: 0.58rem 0.8rem;
  font-size: 0.86rem;
  font-weight: 500;
  cursor: pointer;
  transition:
    background 0.15s,
    box-shadow 0.15s,
    transform 0.08s;
}
.cd-btn:active {
  transform: scale(0.985);
}
.cd-btn:focus-visible {
  outline: 2px solid #4a90d9;
  outline-offset: 2px;
}
.cd-btn-ghost {
  background: #f2f4f7;
  color: #5b6774;
}
.cd-btn-ghost:hover {
  background: #e8ebf0;
}
.cd-btn-danger {
  background: #e74c3c;
  color: #fff;
  box-shadow: 0 4px 12px rgba(231, 76, 60, 0.28);
}
.cd-btn-danger:hover {
  background: #d4402f;
}
.cd-btn-primary {
  background: #4a90d9;
  color: #fff;
  box-shadow: 0 4px 12px rgba(74, 144, 217, 0.28);
}
.cd-btn-primary:hover {
  background: #357abd;
}
@keyframes cd-overlay-in {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}
@keyframes cd-card-in {
  from {
    opacity: 0;
    transform: translateY(12px) scale(0.96);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
.cd-leave-active {
  transition: opacity 0.12s ease;
}
.cd-leave-to {
  opacity: 0;
}
@media (prefers-reduced-motion: reduce) {
  .cd-overlay,
  .cd-card {
    animation: none;
  }
  .cd-leave-active {
    transition: none;
  }
}
</style>
