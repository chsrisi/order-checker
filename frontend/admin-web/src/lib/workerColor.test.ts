import { describe, expect, it } from 'vitest'
import { assignColors, cardLineStyle, hashIndex, PALETTE, workerColor } from './workerColor'

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!
}
function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p)
  return (x! + 0.05) / (y! + 0.05)
}

describe('worker colours', () => {
  it('has 12 entries, each readable on its theme (3:1, WC2)', () => {
    expect(PALETTE).toHaveLength(12)
    for (const c of PALETTE) {
      expect(contrast(c.light, '#FFFFFF')).toBeGreaterThanOrEqual(3)
      expect(contrast(c.dark, '#101014')).toBeGreaterThanOrEqual(3)
      expect(contrast(c.dark, '#18181C')).toBeGreaterThanOrEqual(3)
    }
  })

  it('hashes a name to the same palette index every time', () => {
    expect(hashIndex('budi')).toBe(hashIndex('budi'))
    for (const name of ['a', 'budi', 'siti_2', 'x'.repeat(64)]) {
      const i = hashIndex(name)
      expect(Number.isInteger(i) && i >= 0 && i < PALETTE.length).toBe(true)
    }
  })

  it('gives up to 12 workers distinct colours (WC1)', () => {
    const names = Array.from({ length: 12 }, (_, i) => `worker${i}`)
    expect(new Set(assignColors(names).values()).size).toBe(12)
  })

  it('does not depend on the order of the worker list', () => {
    const names = ['dewi', 'andi', 'budi', 'citra', 'eka', 'fajar']
    expect(assignColors([...names].reverse())).toEqual(assignColors(names))
  })

  it('moves only the later name of a clash', () => {
    // find two names that hash alike
    const first = 'aa'
    let second = ''
    for (let i = 0; !second; i++) if (`ab${i}` > first && hashIndex(`ab${i}`) === hashIndex(first)) second = `ab${i}`
    const assigned = assignColors([second, first])
    expect(assigned.get(first)).toBe(hashIndex(first))
    expect(assigned.get(second)).toBe((hashIndex(first) + 1) % PALETTE.length)
  })

  it('still colours more than 12 workers from the palette', () => {
    const names = Array.from({ length: 20 }, (_, i) => `w${i}`)
    const assigned = assignColors(names)
    expect(assigned.size).toBe(20)
    for (const i of assigned.values()) expect(i).toBeLessThan(PALETTE.length)
  })

  it('uses the plain hash for a name outside the list (WC6) and nothing for no owner', () => {
    const assigned = assignColors(['andi'])
    expect(workerColor('gone', assigned, 'light')).toBe(PALETTE[hashIndex('gone')]!.light)
    expect(workerColor(null, assigned, 'light')).toBeNull()
    expect(workerColor('', assigned, 'dark')).toBeNull()
  })

  it('picks the variant for the theme', () => {
    const assigned = assignColors(['andi'])
    const i = assigned.get('andi')!
    expect(workerColor('andi', assigned, 'light')).toBe(PALETTE[i]!.light)
    expect(workerColor('andi', assigned, 'dark')).toBe(PALETTE[i]!.dark)
  })

  it('draws the card line only for a claimed card (WC3, WC4)', () => {
    expect(cardLineStyle('#2563EB')).toEqual({ boxShadow: 'inset 4px 0 0 #2563EB' })
    expect(cardLineStyle(null)).toEqual({})
  })
})
