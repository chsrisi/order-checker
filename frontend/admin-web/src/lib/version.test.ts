import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { CONSOLE_VERSION } from './version'

describe('console version', () => {
  // Vitest runs from frontend/admin-web (npm test).
  it('is the version in package.json', () => {
    const pkg = JSON.parse(readFileSync(resolve(process.cwd(), 'package.json'), 'utf8'))
    expect(CONSOLE_VERSION).toBe(pkg.version)
    expect(CONSOLE_VERSION).toMatch(/^\d+\.\d+\.\d+$/)
  })
})
