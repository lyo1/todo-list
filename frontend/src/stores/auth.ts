import { reactive } from 'vue'
import { getMe, type UserResponse } from '../api/auth'

interface AuthState {
  token: string | null
  user: UserResponse | null
}

export const authState = reactive<AuthState>({
  token: localStorage.getItem('token'),
  user: null,
})

export function setToken(token: string) {
  authState.token = token
  localStorage.setItem('token', token)
}

export function clearAuth() {
  authState.token = null
  authState.user = null
  localStorage.removeItem('token')
}

export function setUser(user: UserResponse | null) {
  authState.user = user
}

/** 展示名：昵称优先，缺失时退回用户名 */
export function displayName(user: Pick<UserResponse, 'nickname' | 'username'> | null): string {
  if (!user) return ''
  return user.nickname?.trim() || user.username
}

export async function fetchUser() {
  if (!authState.token) return
  try {
    const { data } = await getMe()
    authState.user = data
  } catch {
    clearAuth()
  }
}

export function isLoggedIn() {
  return !!authState.token
}
