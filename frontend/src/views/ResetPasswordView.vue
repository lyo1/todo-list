<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { resetPassword } from '../api/auth'

const route = useRoute()
const token = computed(() => {
  const value = route.query.token
  return Array.isArray(value) ? value[0] || '' : value || ''
})

const password = ref('')
const confirmPassword = ref('')
const error = ref('')
const loading = ref(false)
const done = ref(false)
const message = ref('')

async function handleSubmit() {
  error.value = ''
  if (password.value !== confirmPassword.value) {
    error.value = '两次输入的密码不一致'
    return
  }
  loading.value = true
  try {
    const { data } = await resetPassword(token.value, password.value)
    message.value = data.message
    done.value = true
  } catch (e: any) {
    error.value = e.response?.data?.detail || '重置失败，请稍后重试'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="auth-container">
    <div class="auth-card">
      <h2>设置新密码</h2>

      <template v-if="!token">
        <p class="error">链接缺少重置令牌，可能没有复制完整。</p>
        <p class="tip">请重新申请一封找回密码邮件。</p>
        <router-link class="main-link" to="/forgot-password">去重新申请</router-link>
      </template>

      <template v-else-if="!done">
        <form @submit.prevent="handleSubmit">
          <div class="form-group">
            <label for="password">新密码</label>
            <input
              id="password"
              v-model="password"
              type="password"
              required
              minlength="6"
              autocomplete="new-password"
              placeholder="至少6个字符"
            />
          </div>
          <div class="form-group">
            <label for="confirm-password">确认新密码</label>
            <input
              id="confirm-password"
              v-model="confirmPassword"
              type="password"
              required
              minlength="6"
              autocomplete="new-password"
              placeholder="再输入一次"
            />
          </div>
          <p v-if="error" class="error">{{ error }}</p>
          <button type="submit" :disabled="loading">
            {{ loading ? '提交中...' : '重置密码' }}
          </button>
        </form>
      </template>

      <template v-else>
        <p class="success">{{ message }}</p>
        <router-link class="main-link" to="/login">去登录</router-link>
      </template>

      <p class="switch-link">
        <router-link to="/login">返回登录</router-link>
      </p>
    </div>
  </div>
</template>

<style scoped>
.auth-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 80vh;
}
.auth-card {
  background: #fff;
  border-radius: 8px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
  padding: 2rem;
  width: 100%;
  max-width: 400px;
}
.auth-card h2 {
  text-align: center;
  margin-bottom: 1.5rem;
  color: #333;
}
.form-group {
  margin-bottom: 1rem;
}
.form-group label {
  display: block;
  margin-bottom: 0.4rem;
  font-weight: 500;
  color: #555;
}
.form-group input {
  width: 100%;
  padding: 0.6rem 0.8rem;
  border: 1px solid #ddd;
  border-radius: 4px;
  font-size: 1rem;
  box-sizing: border-box;
}
.form-group input:focus {
  outline: none;
  border-color: #4a90d9;
  box-shadow: 0 0 0 2px rgba(74, 144, 217, 0.2);
}
button {
  width: 100%;
  padding: 0.7rem;
  background: #4a90d9;
  color: #fff;
  border: none;
  border-radius: 4px;
  font-size: 1rem;
  cursor: pointer;
  margin-top: 0.5rem;
}
button:hover:not(:disabled) {
  background: #357abd;
}
button:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}
.error {
  color: #e74c3c;
  margin: 0.5rem 0;
  font-size: 0.9rem;
}
.success {
  color: #27ae60;
  margin-bottom: 1rem;
  font-size: 0.95rem;
}
.tip {
  color: #888;
  font-size: 0.9rem;
  margin-bottom: 1rem;
}
.main-link {
  display: block;
  text-align: center;
  padding: 0.7rem;
  background: #4a90d9;
  color: #fff;
  border-radius: 4px;
  margin-top: 0.5rem;
}
.main-link:hover {
  background: #357abd;
}
.switch-link {
  text-align: center;
  margin-top: 1rem;
  color: #888;
}
.switch-link a {
  color: #4a90d9;
  text-decoration: none;
}
</style>
