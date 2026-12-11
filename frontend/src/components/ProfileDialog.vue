<script setup lang="ts">
/**
 * 个人资料弹窗：改昵称、传头像
 * 头像在前端裁成正方形并压缩到 256px 再上传，避免大图占空间
 */
import { ref, watch } from 'vue'
import { updateMe, type UserResponse } from '../api/auth'
import { uploadCover } from '../api/projects'
import { setUser } from '../stores/auth'
import UserAvatar from './UserAvatar.vue'

const props = defineProps<{
  open: boolean
  user: UserResponse | null
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'saved', user: UserResponse): void
}>()

const nickname = ref('')
const avatarUrl = ref<string | null>(null)
const saving = ref(false)
const uploading = ref(false)
const error = ref('')
const fileInput = ref<HTMLInputElement | null>(null)

watch(
  () => props.open,
  (open) => {
    if (!open) return
    nickname.value = props.user?.nickname?.trim() || props.user?.username || ''
    avatarUrl.value = props.user?.avatar_url ?? null
    error.value = ''
    saving.value = false
    uploading.value = false
  },
  { immediate: true },
)

function close() {
  if (saving.value || uploading.value) return
  emit('close')
}

/** 居中裁成正方形并压缩，返回 jpeg blob */
function compressToSquare(file: File, size: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const image = new Image()
    const objectUrl = URL.createObjectURL(file)
    image.onload = () => {
      const side = Math.min(image.width, image.height)
      const sx = (image.width - side) / 2
      const sy = (image.height - side) / 2
      const canvas = document.createElement('canvas')
      canvas.width = size
      canvas.height = size
      const ctx = canvas.getContext('2d')
      if (!ctx) {
        URL.revokeObjectURL(objectUrl)
        reject(new Error('canvas unavailable'))
        return
      }
      ctx.drawImage(image, sx, sy, side, side, 0, 0, size, size)
      canvas.toBlob(
        (blob) => {
          URL.revokeObjectURL(objectUrl)
          if (blob) resolve(blob)
          else reject(new Error('toBlob failed'))
        },
        'image/jpeg',
        0.85,
      )
    }
    image.onerror = () => {
      URL.revokeObjectURL(objectUrl)
      reject(new Error('image load failed'))
    }
    image.src = objectUrl
  })
}

async function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!file.type.startsWith('image/')) {
    error.value = '请选择 jpg / png / webp 等图片文件'
    return
  }
  if (file.size > 8 * 1024 * 1024) {
    error.value = '图片不要超过 8MB'
    return
  }
  uploading.value = true
  error.value = ''
  try {
    const blob = await compressToSquare(file, 256)
    const { data } = await uploadCover(
      new File([blob], 'avatar.jpg', { type: 'image/jpeg' }),
    )
    avatarUrl.value = data.url
  } catch {
    error.value = '头像上传失败，请稍后重试'
  } finally {
    uploading.value = false
  }
}

async function save() {
  const name = nickname.value.trim()
  if (!name) {
    error.value = '昵称不能为空'
    return
  }
  saving.value = true
  error.value = ''
  try {
    const { data } = await updateMe({ nickname: name, avatar_url: avatarUrl.value })
    setUser(data)
    emit('saved', data)
    emit('close')
  } catch (err) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    error.value = typeof detail === 'string' && detail ? detail : '保存失败，请稍后重试'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <div v-if="open" class="profile-overlay" @click.self="close">
    <div class="profile-modal" role="dialog" aria-modal="true" aria-label="编辑个人资料">
      <div class="profile-modal-head">
        <h3>个人资料</h3>
        <button type="button" class="close-btn" title="关闭" @click="close">&#10005;</button>
      </div>

      <div class="avatar-row">
        <UserAvatar
          :name="nickname || user?.username"
          :src="avatarUrl"
          :user-id="user?.id"
          :size="64"
          :ring="false"
        />
        <div class="avatar-actions">
          <button
            type="button"
            class="btn-secondary"
            :disabled="uploading || saving"
            @click="fileInput?.click()"
          >
            {{ uploading ? '上传中...' : avatarUrl ? '更换头像' : '上传头像' }}
          </button>
          <button
            v-if="avatarUrl"
            type="button"
            class="btn-link"
            :disabled="uploading || saving"
            @click="avatarUrl = null"
          >
            移除头像
          </button>
          <p class="avatar-hint">不传也行，会用昵称首字生成头像</p>
        </div>
        <input
          ref="fileInput"
          type="file"
          accept="image/*"
          class="file-input"
          @change="onFileChange"
        />
      </div>

      <label class="field">
        <span class="field-label">昵称</span>
        <input
          v-model="nickname"
          type="text"
          maxlength="20"
          placeholder="1-20 个字，可以重名"
          :disabled="saving"
        />
      </label>

      <p v-if="error" class="form-error">{{ error }}</p>

      <div class="modal-actions">
        <button type="button" class="btn-link" :disabled="saving" @click="close">取消</button>
        <button
          type="button"
          class="btn-primary"
          :disabled="saving || uploading || !nickname.trim()"
          @click="save"
        >
          {{ saving ? '保存中...' : '保存' }}
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.profile-overlay {
  position: fixed;
  inset: 0;
  background: rgba(22, 30, 42, 0.42);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 3000;
  padding: 1rem;
}
.profile-modal {
  width: min(380px, 100%);
  background: #fff;
  border-radius: 14px;
  padding: 1.1rem 1.2rem 1rem;
  box-shadow: 0 18px 48px rgba(20, 30, 43, 0.24);
}
.profile-modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 0.9rem;
}
.profile-modal-head h3 {
  margin: 0;
  font-size: 1.02rem;
  font-weight: 600;
  color: #2c3e50;
}
.close-btn {
  border: 0;
  background: none;
  color: #98a1ae;
  font-size: 0.95rem;
  cursor: pointer;
  padding: 0.2rem 0.35rem;
}
.close-btn:hover {
  color: #55627a;
}
.avatar-row {
  display: flex;
  align-items: center;
  gap: 0.9rem;
  margin-bottom: 1rem;
}
.avatar-actions {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.3rem;
}
.avatar-hint {
  margin: 0;
  font-size: 0.72rem;
  color: #a3acb9;
}
.file-input {
  display: none;
}
.field {
  display: block;
  margin-bottom: 0.6rem;
}
.field-label {
  display: block;
  font-size: 0.8rem;
  color: #6b7482;
  margin-bottom: 0.3rem;
}
.field input {
  width: 100%;
  box-sizing: border-box;
  padding: 0.5rem 0.65rem;
  border: 1px solid #dfe4ea;
  border-radius: 8px;
  font-size: 0.9rem;
  color: #2c3e50;
  outline: none;
}
.field input:focus {
  border-color: #4a90d9;
  box-shadow: 0 0 0 3px rgba(74, 144, 217, 0.12);
}
.form-error {
  margin: 0.2rem 0 0.4rem;
  font-size: 0.78rem;
  color: #c04545;
}
.modal-actions {
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 0.8rem;
  margin-top: 1rem;
}
.btn-primary {
  border: 0;
  background: #4a90d9;
  color: #fff;
  border-radius: 8px;
  padding: 0.45rem 1rem;
  font-size: 0.86rem;
  cursor: pointer;
}
.btn-primary:disabled {
  background: #a9c4e4;
  cursor: not-allowed;
}
.btn-secondary {
  border: 1px solid #d6dde6;
  background: #fff;
  color: #45505f;
  border-radius: 8px;
  padding: 0.36rem 0.75rem;
  font-size: 0.8rem;
  cursor: pointer;
}
.btn-secondary:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.btn-link {
  border: 0;
  background: none;
  color: #6b7482;
  font-size: 0.8rem;
  cursor: pointer;
  padding: 0;
}
.btn-link:hover {
  color: #4a90d9;
}
</style>
