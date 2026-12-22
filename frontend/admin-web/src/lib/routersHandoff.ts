import { api, type Schemas } from '../api'

/**
 * "Open routers" (T24.5, UNIFIED_LOGIN_SPEC F5, UNIFIED_LOGIN_DELTA U4). The server says whether
 * the account may open routers and routers is configured (`GET /auth/handoff`); a click asks for
 * a one-time code (`POST /auth/handoff`) and opens routers' sign-in page with the code in the
 * fragment, so it never reaches a server log or a Referer.
 */

/** Whether the console offers "Open routers"; false when the server can't say. */
export async function routersAvailable(): Promise<boolean> {
  try {
    return (await api().get<Schemas['HandoffAvailability']>('/auth/handoff')).available
  } catch {
    return false
  }
}

/** The address to open: the server's `url` with the code in the fragment. */
export function handoffAddress(answer: Schemas['HandoffResponse']): string {
  return `${answer.url}#code=${encodeURIComponent(answer.code)}`
}

/**
 * Opens routers in a new tab. The tab is opened **before** the request (a tab opened after an
 * await is blocked as a pop-up) and loses its link back to the console (`opener = null`) before
 * it leaves `about:blank`. On failure the tab is closed and the error is thrown.
 */
export async function openRouters(
  open: (url: string, target: string, features?: string) => Window | null = window.open.bind(window),
) {
  const tab = open('', '_blank')
  try {
    const answer = await api().post<Schemas['HandoffResponse']>('/auth/handoff')
    if (!tab) {
      // The blank tab was blocked: try once more with the address, without a link back.
      open(handoffAddress(answer), '_blank', 'noopener,noreferrer')
      return
    }
    tab.opener = null
    tab.location.href = handoffAddress(answer)
  } catch (e) {
    tab?.close()
    throw e
  }
}
