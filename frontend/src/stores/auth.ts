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
