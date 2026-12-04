import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { apiError, type FetchFn, type TokenSource } from '../api/http'
import type { components } from '../api/schema'
import { asLang, DEFAULT_LANG, setLanguage, t, type Key, type Lang } from '../i18n'

type Token = components['schemas']['Token']

/** sessionStorage key of the refresh token (P-20: closing the tab ends the session). */
export const REFRESH_KEY = 'oc_console_refresh'

function tokenClaims(token: string): Record<string, unknown> | null {
  try {
    const part = token.split('.')[1]
    if (!part) return null
    const claims = JSON.parse(atob(part.replace(/-/g, '+').replace(/_/g, '/'))) as unknown
    return claims && typeof claims === 'object' ? (claims as Record<string, unknown>) : null
  } catch {
    return null
  }
}

export function tokenSubject(token: string): string | null {
  const sub = tokenClaims(token)?.sub
  return typeof sub === 'string' ? sub : null
}

/** The account's language from the `lang` claim; a token without it means Indonesian (P-40). */
export function tokenLanguage(token: string): Lang {
  return asLang(tokenClaims(token)?.lang)
}

/**
 * Admin session (T7.2). The access token lives only in memory; the refresh token in
 * sessionStorage, so a reload keeps the session and closing the tab ends it. Concurrent 401s
 * share one refresh, and a failed refresh logs out.
 *
 * Language (T10.9, LQ16, LQ19): a session start (login, or `restore()` after a reload, which runs
 * before mount) shows the token's `lang`; a later refresh keeps the language on screen, so a change
 * made elsewhere applies at the next session start. Logging out returns to Indonesian.
 */
export const useSession = defineStore('session', () => {
  const accessToken = ref<string | null>(null)
  const status = ref<'restoring' | 'loggedOut' | 'loggedIn'>('restoring')
  const notice = ref<string | null>(null)
  const username = computed(() => (accessToken.value ? tokenSubject(accessToken.value) : null))
  let fetchFn: FetchFn = (input, init) => fetch(input, init)
  let refreshing: Promise<boolean> | null = null

  function useFetch(fn: FetchFn) {
    fetchFn = fn
  }

  function store(tokens: Token) {
    if (status.value !== 'loggedIn') setLanguage(tokenLanguage(tokens.access_token))
    accessToken.value = tokens.access_token
    sessionStorage.setItem(REFRESH_KEY, tokens.refresh_token)
    status.value = 'loggedIn'
    notice.value = null
  }

  function clear(message: Key | null) {
    setLanguage(DEFAULT_LANG)
    accessToken.value = null
    sessionStorage.removeItem(REFRESH_KEY)
    status.value = 'loggedOut'
    notice.value = message && t(message)
  }

  async function post(path: string, body: unknown): Promise<Response> {
    return fetchFn(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  }

  async function login(user: string, password: string) {
    const response = await post('/auth/admin', { username: user.trim(), password })
    if (!response.ok) throw await apiError(response)
    store((await response.json()) as Token)
  }

  function refresh(): Promise<boolean> {
    refreshing ??= (async () => {
      const token = sessionStorage.getItem(REFRESH_KEY)
      if (!token) {
        if (status.value !== 'loggedOut') clear(status.value === 'loggedIn' ? 'session.ended' : null)
        return false
      }
      try {
        const response = await post('/auth/refresh', { refresh_token: token })
        if (response.ok) {
          store((await response.json()) as Token)
          return true
        }
        if (response.status === 401 || response.status === 400) {
          clear(status.value === 'loggedIn' ? 'session.ended' : null)
          return false
        }
      } catch {
        // network error: keep the refresh token for the next attempt
      }
      if (status.value === 'restoring') status.value = 'loggedOut'
      return false
    })().finally(() => {
      refreshing = null
    })
    return refreshing
  }

  /** Called once at startup: a reload within the tab resumes the session. */
  async function restore() {
    if (sessionStorage.getItem(REFRESH_KEY)) await refresh()
    else status.value = 'loggedOut'
  }

  async function logout() {
    const token = sessionStorage.getItem(REFRESH_KEY)
    clear(null)
    if (token) await post('/auth/logout', { refresh_token: token }).catch(() => undefined)
  }

  const tokens: TokenSource = { accessToken: () => accessToken.value, refresh }

  return { accessToken, status, notice, username, login, logout, refresh, restore, tokens, useFetch }
})
