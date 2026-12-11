import { reactive } from 'vue'

export type ConfirmTone = 'danger' | 'primary'

export interface ConfirmOptions {
  /** 卡片标题，如「删除待办」 */
  title: string
  /** 主要说明 */
  message: string
  /** 补充说明，会显示在灰底提示条里 */
  detail?: string
  confirmText?: string
  cancelText?: string
  /** danger 用于删除等破坏性操作，primary 用于普通确认 */
  tone?: ConfirmTone
}

export interface ConfirmState {
  open: boolean
  title: string
  message: string
  detail: string
  confirmText: string
  cancelText: string
  tone: ConfirmTone
}

/**
 * 卡片式确认弹窗：把原来的 window.confirm 换成卡片弹窗。
 * 用法：if (!(await askConfirm({ title, message }))) return
 */
export function useConfirm() {
  const confirmState = reactive<ConfirmState>({
    open: false,
    title: '',
    message: '',
    detail: '',
    confirmText: '确认',
    cancelText: '取消',
    tone: 'danger',
  })

  let resolver: ((ok: boolean) => void) | null = null

  function askConfirm(options: ConfirmOptions): Promise<boolean> {
    // 上一个弹窗还没回答就被新请求覆盖时，按取消处理，避免 Promise 悬挂
    if (resolver) {
      resolver(false)
      resolver = null
    }
    confirmState.title = options.title
    confirmState.message = options.message
    confirmState.detail = options.detail ?? ''
    confirmState.confirmText = options.confirmText ?? '确认'
    confirmState.cancelText = options.cancelText ?? '取消'
    confirmState.tone = options.tone ?? 'danger'
    confirmState.open = true
    return new Promise<boolean>((resolve) => {
      resolver = resolve
    })
  }

  function answerConfirm(ok: boolean) {
    if (!confirmState.open) return
    confirmState.open = false
    const done = resolver
    resolver = null
    done?.(ok)
  }

  return { confirmState, askConfirm, answerConfirm }
}
