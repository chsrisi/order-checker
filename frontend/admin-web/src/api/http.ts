/**
 * Fetch wrapper for the admin API (T7.2). Same-origin paths (nginx proxies them), a bearer
 * token from the session, and one refresh on 401 before the request is retried once.
 */
import { t } from '../i18n'

/**
 * A refused request. `code` and `params` come from the error body on /admin and /auth/admin
 * (docs/API.md "Error codes", T10.3); `lib/errors.ts` turns them into the console's own words.
 */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string,
    readonly code: string | null = null,
    readonly params: Readonly<Record<string, string>> = {},
  ) {
    super(`${status}: ${detail}`)
  }
}

/** An error answer's parts; never throws. */
export interface ErrorParts {
  detail: string
  code: string | null
  params: Record<string, string>
}

export interface TokenSource {
  /** The current access token, or null when logged out. */
  accessToken(): string | null
  /** Gets a new access token with the refresh token; false means the session is over. */
  refresh(): Promise<boolean>
}

export type FetchFn = (input: string, init?: RequestInit) => Promise<Response>

export async function readError(response: Response): Promise<ErrorParts> {
  let body: { detail?: unknown; code?: unknown; params?: unknown } = {}
  try {
    body = ((await response.json()) ?? {}) as typeof body
  } catch {
    // not JSON
  }
  const code = typeof body.code === 'string' ? body.code : null
  const params: Record<string, string> = {}
  if (body.params && typeof body.params === 'object') {
    for (const [key, value] of Object.entries(body.params)) if (typeof value === 'string') params[key] = value
  }
  let detail = response.statusText || t('http.failed')
  if (typeof body.detail === 'string') detail = body.detail
  else if (Array.isArray(body.detail)) detail = body.detail.map((d: { msg?: string }) => d.msg ?? '').join('; ')
  return { detail, code, params }
}

/** The [ApiError] for a failed response. */
export async function apiError(response: Response): Promise<ApiError> {
  const { detail, code, params } = await readError(response)
  return new ApiError(response.status, detail, code, params)
}

export class HttpClient {
  constructor(
    private readonly tokens: TokenSource,
    private readonly fetchFn: FetchFn = (input, init) => fetch(input, init),
  ) {}

  /** Sends with the bearer token, refreshing once on 401; throws [ApiError] unless 2xx. A
   *  `FormData` body goes as multipart (the browser sets the boundary); anything else as JSON. */
  async send(method: string, path: string, body?: unknown, headers: Record<string, string> = {}): Promise<Response> {
    const form = body instanceof FormData
    const attempt = () => {
      const token = this.tokens.accessToken()
      return this.fetchFn(path, {
        method,
        headers: {
          ...(body !== undefined && !form ? { 'Content-Type': 'application/json' } : {}),
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...headers,
        },
        body: form ? body : body !== undefined ? JSON.stringify(body) : undefined,
      })
    }
    let response = await attempt()
    if (response.status === 401 && (await this.tokens.refresh())) response = await attempt()
    if (!response.ok) throw await apiError(response)
    return response
  }

  async request<T>(method: string, path: string, body?: unknown, headers: Record<string, string> = {}): Promise<T> {
    const response = await this.send(method, path, body, headers)
    if (response.status === 204) return undefined as T
    const type = response.headers.get('Content-Type') ?? ''
    return (type.includes('application/json') ? await response.json() : await response.text()) as T
  }

  get<T>(path: string, headers?: Record<string, string>) {
    return this.request<T>('GET', path, undefined, headers)
  }

  post<T>(path: string, body?: unknown, headers?: Record<string, string>) {
    return this.request<T>('POST', path, body, headers)
  }

  put<T>(path: string, body?: unknown) {
    return this.request<T>('PUT', path, body)
  }

  patch<T>(path: string, body?: unknown) {
    return this.request<T>('PATCH', path, body)
  }

  delete<T>(path: string) {
    return this.request<T>('DELETE', path)
  }

  /** A history page: the rows plus `X-Total-Count` (T5.2). */
  async page<T>(path: string): Promise<{ items: T[]; total: number }> {
    const response = await this.send('GET', path)
    const items = (await response.json()) as T[]
    const total = Number(response.headers.get('X-Total-Count'))
    return { items, total: Number.isFinite(total) && response.headers.has('X-Total-Count') ? total : items.length }
  }

  /** Downloads a file (CSV exports) with the server's file name when it sends one. */
  async file(path: string): Promise<{ blob: Blob; name: string | null }> {
    const response = await this.send('GET', path)
    const disposition = response.headers.get('Content-Disposition') ?? ''
    const name = /filename="?([^";]+)"?/i.exec(disposition)?.[1] ?? null
    return { blob: await response.blob(), name }
  }
}

/** Builds `path?k=v` from the defined, non-empty values. */
export function withQuery(path: string, params: Record<string, string | number | null | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value))
  }
  const text = query.toString()
  return text ? `${path}?${text}` : path
}
