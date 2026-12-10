<script setup lang="ts">
import { ref } from 'vue'
import { forgotPassword } from '../api/auth'

const email = ref('')
const error = ref('')
const loading = ref(false)
const sent = ref(false)
const message = ref('')
const resetUrl = ref('')

async function handleSubmit() {
  error.value = ''
  loading.value = true
  try {
    const { data } = await forgotPassword(email.value)
    message.value = data.message
    resetUrl.value = data.reset_url || ''
    sent.value = true
  } catch (e: any) {
    error.value = e.response?.data?.detail || '发送失败，请稍后重试'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="auth-container">
    <div class="auth-card">
      <h2>找回密码</h2>

      <template v-if="!sent">
        <p class="tip">输入注册时使用的邮箱，我们会给你发送一封重置密码的邮件。</p>
        <form @submit.prevent="handleSubmit">
          <div class="form-group">
            <label for="email">邮箱</label>
            <input
              id="email"
              v-model="email"
              type="email"
              required
              autocomplete="email"
              placeholder="example@mail.com"
            />
          </div>
          <p v-if="error" class="error">{{ error }}</p>
          <button type="submit" :disabled="loading">
            {{ loading ? '发送中...' : '发送重置链接' }}
          </button>
        </form>
      </template>

      <template v-else>
        <p class="success">{{ message }}</p>
        <p v-if="resetUrl" class="dev-hint">
          本地开发模式（后端未配置 SMTP），可直接打开：
          <a :href="resetUrl">重置密码链接</a>
        </p>
        <p class="tip">没收到邮件？检查一下垃圾箱，或稍后重试。</p>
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
.tip {
  color: #888;
  font-size: 0.9rem;
  margin-bottom: 1rem;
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
  margin-bottom: 0.8rem;
  font-size: 0.95rem;
  line-height: 1.5;
}
.dev-hint {
  background: #f4f8fd;
  border: 1px dashed #b7d3ef;
  border-radius: 4px;
  padding: 0.6rem 0.8rem;
  font-size: 0.88rem;
  color: #555;
  margin-bottom: 0.8rem;
  word-break: break-all;
}
.dev-hint a {
  color: #4a90d9;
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
