import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { describe, expect, it } from 'vitest'

/**
 * The console's CSS rules (docs/CODE_RULES.md §2.4), read from the source:
 *
 * - A media query can't use `var()`: the production build (lightningcss) fails on it (T19.6's
 *   scaling put `calc(767px * var(--oc-scale))` in one). Breakpoints stay in plain px.
 * - Text sizes come from the tokens (`--oc-font`, `--oc-font-note`, `--oc-font-small`,
 *   `--oc-title`, `--oc-figure`, `--oc-display`), never a pixel size of their own.
 * - Every other length scales with the size factor: `calc(Npx * var(--oc-scale, 1))` or a token.
 *   Hairlines (below 2 px) stay as they are.
 * - Colours: greys and status colours from the tokens in App.vue (`--oc-line`, `--oc-fill`,
 *   `--oc-warning`, …). A literal colour needs `oc-allow-colour` and its reason on the line.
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

  const vue = () => files(join(__dirname, '..')).filter((path) => path.endsWith('.vue'))
  /** [path:line, text] of every line in a file's <style> blocks, and of its inline style="…" attributes. */
  function cssLines(path: string): [string, string][] {
    const text = readFileSync(path, 'utf8')
    const out: [string, string][] = []
    const lineOf = (index: number) => text.slice(0, index).split('\n').length
    for (const block of text.matchAll(/<style[^>]*>([\s\S]*?)<\/style>/g)) {
      const start = lineOf(block.index ?? 0)
      block[1]!.split('\n').forEach((line, i) => out.push([`${path}:${start + i}`, line]))
    }
    for (const attr of text.matchAll(/\sstyle="([^"]*)"/g)) out.push([`${path}:${lineOf(attr.index ?? 0)}`, attr[1]!])
    return out
  }

  it('draws text at the token sizes', () => {
    const bad = vue().flatMap((path) =>
      cssLines(path)
        .filter(([, line]) => /font-size:\s*(\d|calc\()/.test(line))
        .filter(([, line]) => !/font-size:\s*calc\((?!(12|13|14|16|22|28)px)\d+px \* var\(--oc-scale, 1\)\)/.test(line))
        .map(([at, line]) => `${at} ${line.trim()}`),
    )
    expect(bad).toEqual([])
  })

  it('scales every length with the size factor', () => {
    const prop = /(?:^|[;{\s])(margin|padding|gap|row-gap|column-gap|top|right|bottom|left|(?:min-|max-)?(?:height|width))(?:-[a-z]+)?\s*:\s*([^;]+)/g
    const bad = vue().flatMap((path) =>
      cssLines(path)
        .filter(([, line]) => !line.includes('@media'))
        .flatMap(([at, line]) =>
          [...line.matchAll(prop)]
            .filter(([, , value]) => !value!.includes('calc(') && !value!.includes('var(') && /(?<![\w.])([2-9]|\d{2,})(\.\d+)?px/.test(value!))
            .map(([m]) => `${at} ${m.trim()}`),
        ),
    )
    expect(bad).toEqual([])
  })

  it('takes its colours from the tokens', () => {
    const bad = vue()
      .filter((path) => !path.endsWith('App.vue'))
      .flatMap((path) =>
        cssLines(path)
          .filter(([, line]) => /#[0-9a-fA-F]{3,8}\b|rgba?\(/.test(line) && !line.includes('oc-allow-colour'))
          .map(([at, line]) => `${at} ${line.trim()}`),
      )
    expect(bad).toEqual([])
  })
})
