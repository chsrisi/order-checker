/**
 * What a marketplace's authorization redirect carries (Dev → Marketplaces): read from a pasted
 * address, or from this page's own query when the redirect points at it. TikTok's carries `code`
 * and our `state`; Shopee's `code` and `shop_id`. Anything else in it is ignored. A bare code
 * (no `=` anywhere) counts as the code alone.
 */
export interface RedirectParams {
  code: string
  state: string | null
  shopId: string | null
}

export function redirectParams(address: string): RedirectParams | null {
  const text = address.trim()
  if (!text) return null
  if (!/[=?]/.test(text)) return { code: text, state: null, shopId: null }
  let query: URLSearchParams
  try {
    query = new URL(text).searchParams
  } catch {
    // only the query part, or "code=…&state=…"
    query = new URLSearchParams(text.includes('?') ? text.slice(text.indexOf('?') + 1) : text)
  }
  const code = query.get('code')?.trim() ?? ''
  if (!code) return null
  return { code, state: query.get('state')?.trim() || null, shopId: query.get('shop_id')?.trim() || null }
}

/** Which marketplace a redirect is from: TikTok's carries our `state`, Shopee's never does. */
export function redirectSource(p: RedirectParams): 'tiktok' | 'shopee' {
  return p.state ? 'tiktok' : 'shopee'
}
