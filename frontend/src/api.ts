export interface PageInfo {
  page: number
  page_size: number
  total: number
}

export interface PageResult<T> {
  data: T[]
  pagination: PageInfo
}

type Query = Record<string, string | number | boolean | null | undefined>

interface Options {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE'
  query?: Query
  body?: unknown
}

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message)
  }
}

let csrfToken = ''

export function setCsrfToken(token: string) {
  csrfToken = token
}

async function request<T>(path: string, options: Options): Promise<T> {
  const url = new URL('/api/v1' + path, location.origin)
  for (const [key, value] of Object.entries(options.query ?? {})) {
    if (value !== null && value !== undefined && value !== '') url.searchParams.set(key, String(value))
  }
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (csrfToken && options.method && options.method !== 'GET') headers['X-CSRF-Token'] = csrfToken
  const response = await fetch(url, {
    method: options.method ?? 'GET',
    credentials: 'same-origin',
    cache: 'no-store',
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
  })
  const body = await response.json().catch(() => null)
  if (!response.ok || body === null) {
    const error = body?.error
    if (response.status === 401 && path !== '/auth/login' && path !== '/auth/me') {
      window.dispatchEvent(new Event('stockflow:session-ended'))
    }
    throw new ApiError(response.status, error?.code ?? 'REQUEST_FAILED', error?.message ?? '请求失败，请检查连接后重试', error?.details)
  }
  return body as T
}

export async function api<T>(path: string, options: Options = {}): Promise<T> {
  const response = await request<{ data: T }>(path, options)
  return response.data
}

export function getPage<T>(path: string, query: Query = {}): Promise<PageResult<T>> {
  return request(path, { query })
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : '无法连接 StockFlow，请稍后重试'
}
