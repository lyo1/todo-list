import client from './client'

export interface UserResponse {
  id: number
  username: string
  email: string
  created_at: string
}

export interface Token {
  access_token: string
  token_type: string
}

export interface RegisterPayload {
  username: string
  email: string
  password: string
}

export function register(payload: RegisterPayload) {
  return client.post<UserResponse>('/auth/register', payload)
}

export function login(username: string, password: string) {
  const form = new URLSearchParams()
  form.append('username', username)
  form.append('password', password)
  return client.post<Token>('/auth/login', form, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })
}

export function getMe() {
  return client.get<UserResponse>('/auth/me')
}
