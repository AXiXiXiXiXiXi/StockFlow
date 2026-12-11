import { shallowRef } from 'vue'
import { api, ApiError, setCsrfToken } from './api'
import type { UserSession } from './types'

export const session = shallowRef<UserSession | null>(null)
let restored = false
let pending: Promise<void> | undefined

function setSession(value: UserSession | null) {
  session.value = value
  setCsrfToken(value?.csrf_token ?? '')
}

export function restoreSession() {
  if (restored) return Promise.resolve()
  if (!pending) {
    pending = api<UserSession>('/auth/me').then(setSession).catch((error: unknown) => {
      if (!(error instanceof ApiError && error.status === 401)) throw error
      setSession(null)
    }).then(() => { restored = true }).finally(() => { pending = undefined })
  }
  return pending
}

export async function signIn(username: string, password: string) {
  setSession(await api<UserSession>('/auth/login', { method: 'POST', body: { username, password } }))
  restored = true
}

export async function signOut() {
  await api('/auth/logout', { method: 'POST' })
  setSession(null)
}

export function expireSession() {
  setSession(null)
  restored = true
}

export function can(permission?: string) {
  return !permission || Boolean(session.value?.permissions.includes(permission))
}
