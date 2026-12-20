import { lightTheme, type GlobalThemeOverrides } from 'naive-ui'

/**
 * Size tokens (IMPLEMENTATION_PLAN T19.4, P-287, P-293): everything the console draws, at one
 * factor (`lib/size.ts`; 0.8 by default).
 *
 * - **Naive UI:** every size a component theme uses, scaled. Each component's `self()` gives its
 *   variables at Naive's defaults; the ones that are pixel lengths ("13px", "0 14px", "11px 8px 0
 *   12px") are multiplied, colours and everything else left alone, so the same overrides serve the
 *   light and the dark theme. Corner radii stay as they are.
 * - **Ours:** CSS variables on the root for what Naive doesn't draw (top bar, sidebar, content
 *   padding, page titles). Pages use `var(--oc-…)` instead of fixed pixels, and any other length
 *   as `calc(13px * var(--oc-scale, 1))`.
 *
 * Text keeps a fraction (11.2 px at 80 %, as the browser zoom the maintainer chose draws it);
 * other lengths round to whole pixels.
 */

const LENGTH = /^(?:-?\d*\.?\d+px|0)(?: (?:-?\d*\.?\d+px|0))*$/

function scaleLength(value: string, factor: number, text: boolean): string {
  return value
    .split(' ')
    .map((part) => {
      if (!part.endsWith('px')) return part
      const n = parseFloat(part) * factor
      return `${text ? Math.round(n * 10) / 10 : Math.round(n)}px`
    })
    .join(' ')
}

function scaleVars(vars: Record<string, unknown>, factor: number): Record<string, string> {
  const out: Record<string, string> = {}
  for (const [key, value] of Object.entries(vars)) {
    if (typeof value !== 'string' || !value.includes('px') || !LENGTH.test(value)) continue
    if (/borderRadius/i.test(key)) continue
    out[key] = scaleLength(value, factor, /fontSize/i.test(key))
  }
  return out
}

type ComponentTheme = { self?: (vars: typeof lightTheme.common) => Record<string, unknown> }

const cache = new Map<number, GlobalThemeOverrides>()

/** Naive UI overrides at [factor]; null at 1 (Naive's own sizes). */
export function naiveOverrides(factor: number): GlobalThemeOverrides | null {
  if (factor === 1) return null
  const hit = cache.get(factor)
  if (hit) return hit
  const overrides: Record<string, Record<string, string>> = { common: scaleVars(lightTheme.common, factor) }
  for (const [name, theme] of Object.entries(lightTheme as unknown as Record<string, ComponentTheme>)) {
    if (name === 'common' || typeof theme?.self !== 'function') continue
    const scaled = scaleVars(theme.self(lightTheme.common), factor)
    if (Object.keys(scaled).length) overrides[name] = scaled
  }
  cache.set(factor, overrides as GlobalThemeOverrides)
  return overrides as GlobalThemeOverrides
}

/** The console's own sizes at 100 % (what it drew before T19.4). */
export const BASE = {
  barHeight: 48,
  sideWidth: 210,
  contentPad: 20,
  contentPadPhone: 12,
  font: 14,
  fontSmall: 12,
  fontNote: 13,
  title: 16,
  /** A number on a dashboard card. */
  figure: 22,
  /** A code a person reads off the screen (login approval, enrollment). */
  display: 28,
  gap: 12,
} as const

/** The CSS variables for [factor], set on `<html>` by App.vue. */
export function cssTokens(factor: number): Record<string, string> {
  const px = (n: number) => `${Math.round(n * factor)}px`
  const text = (n: number) => `${Math.round(n * factor * 10) / 10}px`
  return {
    '--oc-scale': String(factor),
    '--oc-bar-h': px(BASE.barHeight),
    '--oc-side-w': px(BASE.sideWidth),
    '--oc-pad': px(BASE.contentPad),
    '--oc-pad-phone': px(BASE.contentPadPhone),
    '--oc-font': text(BASE.font),
    '--oc-font-small': text(BASE.fontSmall),
    '--oc-font-note': text(BASE.fontNote),
    '--oc-title': text(BASE.title),
    '--oc-figure': text(BASE.figure),
    '--oc-display': text(BASE.display),
    '--oc-gap': px(BASE.gap),
  }
}

/** One of the lengths above in pixels, for code that needs a number (layout props, measuring). */
export function tokenPx(name: keyof typeof BASE, factor: number): number {
  return Math.round(BASE[name] * factor)
}
