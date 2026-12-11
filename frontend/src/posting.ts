import { api } from './api'
import { storeTimeZone } from './dateTime'

export function localBusinessDate() {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: storeTimeZone }).format(new Date())
}

export function usePostingRequest() {
  let previous: { signature: string; key: string } | undefined
  return async function post<T>(path: string, body: Record<string, unknown>, method: 'POST' | 'PUT' = 'POST') {
    const signature = JSON.stringify([path, method, body])
    if (!previous || previous.signature !== signature) previous = { signature, key: crypto.randomUUID() }
    const result = await api<T>(path, { method, body: { ...body, idempotency_key: previous.key } })
    previous = undefined
    return result
  }
}
