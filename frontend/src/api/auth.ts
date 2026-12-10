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

export interface ForgotPasswordResponse {
  message: string
  /** 仅本地开发（后端未配置 SMTP）时返回，方便直接打开重置链接 */
  reset_url: string | null
}

export interface MessageResponse {
  message: string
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

/** 申请重置密码：后端会给注册邮箱发送一次性重置链接 */
export function forgotPassword(email: string) {
  return client.post<ForgotPasswordResponse>('/auth/forgot-password', { email })
}

/** 用邮件里的令牌设置新密码 */
export function resetPassword(token: string, newPassword: string) {
  return client.post<MessageResponse>('/auth/reset-password', {
    token,
    new_password: newPassword,
  })
}
