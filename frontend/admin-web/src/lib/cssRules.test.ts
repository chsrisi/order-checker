import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * CSS rules a unit test would never see but the production build fails on (lightningcss): a
 * media query can't use `var()` (T19.6's scaling put `calc(767px * var(--oc-scale))` in one and
 * broke `vite build`). Breakpoints stay in plain px.
 */
function files(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    return statSync(path).isDirectory() ? files(path) : /\.(vue|css)$/.test(name) ? [path] : []
  })
}

describe('console CSS', () => {
  it('has no var() or calc() in a media query', () => {
    const bad = files(join(__dirname, '..')).flatMap((path) =>
      readFileSync(path, 'utf8')
        .split('\n')
        .map((line, i) => [line, i + 1] as const)
        .filter(([line]) => /@media[^{]*(var\(|calc\()/.test(line))
        .map(([, n]) => `${path}:${n}`),
    )
    expect(bad).toEqual([])
  })
})
