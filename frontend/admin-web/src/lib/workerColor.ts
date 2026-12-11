/**
 * Worker colours (T15.1, CONSOLE_UX_DELTA round 1, P-92). Nothing is stored: a username hashes
 * to one of 12 palette entries, and the known worker list (sorted) moves a clash to the next
 * free entry, so up to 12 workers never share a colour (WC1). A name outside the list (deleted
 * worker, old History rows) uses the plain hash (WC6). The name is always shown next to the
 * colour: the colour is a cue, not the identity.
 */

export type ThemeName = 'light' | 'dark'

/** Light entries are for the light theme's white cards, dark ones for the dark theme (WC2). */
export const PALETTE: ReadonlyArray<{ light: string; dark: string }> = [
  { light: '#2563EB', dark: '#60A5FA' }, // blue
  { light: '#0F766E', dark: '#2DD4BF' }, // teal
  { light: '#7C3AED', dark: '#A78BFA' }, // violet
  { light: '#C026D3', dark: '#E879F9' }, // fuchsia
  { light: '#C2410C', dark: '#FB923C' }, // rust
  { light: '#0E7490', dark: '#22D3EE' }, // cyan
  { light: '#DB2777', dark: '#F472B6' }, // pink
  { light: '#4D7C0F', dark: '#A3E635' }, // olive
  { light: '#475569', dark: '#CBD5E1' }, // slate
  { light: '#1E40AF', dark: '#93C5FD' }, // navy
  { light: '#92400E', dark: '#D6A76E' }, // brown
  { light: '#86198F', dark: '#F0ABFC' }, // plum
]

/** FNV-1a (32 bit) of the username, as a palette index. */
export function hashIndex(username: string): number {
  let h = 0x811c9dc5
  for (let i = 0; i < username.length; i++) {
    h ^= username.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  return (h >>> 0) % PALETTE.length
}

/** Palette index per known worker: sorted by username, a clash moves to the next free entry. */
export function assignColors(usernames: readonly string[]): Map<string, number> {
  const out = new Map<string, number>()
  const taken = new Set<number>()
  for (const name of [...new Set(usernames)].sort()) {
    let i = hashIndex(name)
    if (taken.size < PALETTE.length) while (taken.has(i)) i = (i + 1) % PALETTE.length
    taken.add(i)
    out.set(name, i)
  }
  return out
}

/** The colour for [username] in [theme], or null for no owner. */
export function workerColor(username: string | null | undefined, assigned: ReadonlyMap<string, number>, theme: ThemeName): string | null {
  if (!username) return null
  return PALETTE[assigned.get(username) ?? hashIndex(username)]![theme]
}

/** The order card's left line (WC3): an inset shadow, so the layout does not move. None when unclaimed (WC4). */
export function cardLineStyle(color: string | null): Record<string, string> {
  return color ? { boxShadow: `inset 4px 0 0 ${color}` } : {}
}
