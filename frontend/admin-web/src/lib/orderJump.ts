import { nextTick } from 'vue'
import type { RouteLocationRaw } from 'vue-router'

/** The Orders link for one order (T15.2): Ongoing, scrolled to it and highlighted. */
export function orderJumpLink(sn: string): RouteLocationRaw {
  return { path: '/orders', query: { sn } }
}

/** Highlight length; the CSS fade in OrdersView matches it (OJ2). */
export const JUMP_HIGHLIGHT_MS = 2000

export function prefersReducedMotion(): boolean {
  return typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/**
 * The element marked `data-jump="<sn>"` once it is rendered: the tab switch and the opened
 * group render over a few ticks, so this retries for up to [tries] frames.
 */
export async function findJumpTarget(sn: string, tries = 30, root: ParentNode = document): Promise<HTMLElement | null> {
  const selector = `[data-jump="${CSS.escape(sn)}"]`
  for (let i = 0; i < tries; i++) {
    await nextTick()
    const el = root.querySelector<HTMLElement>(selector)
    if (el) return el
    await new Promise((resolve) => requestAnimationFrame(() => resolve(null)))
  }
  return null
}
