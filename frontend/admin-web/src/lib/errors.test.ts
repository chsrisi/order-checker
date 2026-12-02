import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { afterEach, describe, expect, it } from 'vitest'
import { ApiError, readError } from '../api/http'
import { setLanguage } from '../i18n'
import { en } from '../i18n/en'
import { id } from '../i18n/id'
import { codeText, errorText } from './errors'

/** The "Error codes" table in docs/API.md: code → the params its row names. */
function apiCodes(): Map<string, string[]> {
  const api = readFileSync(resolve(process.cwd(), '../../docs/API.md'), 'utf8') // vitest runs from admin-web
  const table = api.slice(api.indexOf('### Error codes'), api.indexOf('## WebSocket protocol'))
  const codes = new Map<string, string[]>()
  for (const [, code, params] of table.matchAll(/^\| `([a-z_]+)` \| \d+ \| ([^|]*)\|/gm)) {
    codes.set(code as string, [...(params as string).matchAll(/`(\w+)`/g)].map((m) => m[1] as string))
  }
  return codes
}

const placeholders = (text: string) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1])
const errorKeys = (dict: object) => Object.keys(dict).filter((k) => k.startsWith('error.'))

describe('error codes', () => {
  it('have console words for every code in docs/API.md, and no others', () => {
    const codes = apiCodes()
    expect(codes.size).toBeGreaterThan(50)
    expect(errorKeys(id).sort()).toEqual([...codes.keys()].map((c) => `error.${c}`).sort())
    expect(errorKeys(en).sort()).toEqual(errorKeys(id).sort())
  })

  it('only name params the server sends for that code', () => {
    for (const [code, params] of apiCodes()) {
      const key = `error.${code}` as keyof typeof id
      for (const name of placeholders(id[key] as string)) expect(params, `${code} {${name}}`).toContain(name)
      expect(placeholders(en[key] as string).sort(), code).toEqual(placeholders(id[key] as string).sort())
    }
  })
})

describe('errorText', () => {
  afterEach(() => setLanguage('en'))

  it('uses the console words for a known code, in the chosen language', () => {
    const e = new ApiError(409, 'Only 1 of A picked, 3 requested', 'pick_quantity_exceeded', { sku: 'A', picked: '1', requested: '3' })
    expect(errorText(e)).toBe('Only 1 of A picked, 3 requested.')
    setLanguage('id')
    expect(errorText(e)).toBe('Baru 1 A yang diambil, diminta 3.')
  })

  it('shows statuses and task types with the console labels', () => {
    setLanguage('id')
    expect(codeText('task_not_open', { status: 'done' })).toBe('Tugas ini sudah tidak terbuka (status: Selesai).')
    expect(codeText('order_picking_closed', { status: 'CANCELLED' })).toBe('Pesanan berstatus Pembatalan di marketplace: tidak bisa diambil lagi.')
    expect(codeText('task_wrong_type', { type: 'count' })).toBe('Tindakan ini tidak cocok untuk tugas Hitung.')
    expect(codeText('device_status_conflict', { status: 'unknown_state' })).toContain('(unknown_state)')
  })

  it('falls back to the server text for an unknown code, a missing param or no code', () => {
    expect(errorText(new ApiError(409, 'Something new', 'brand_new_code'))).toBe('409: Something new')
    expect(errorText(new ApiError(404, 'Item X not found', 'item_not_found'))).toBe('404: Item X not found')
    expect(errorText(new ApiError(500, 'Boom'))).toBe('500: Boom')
    expect(codeText(null)).toBeNull()
  })

  it('passes other errors through', () => {
    expect(errorText(new TypeError('NetworkError'))).toBe('NetworkError')
    expect(errorText('plain')).toBe('plain')
  })
})

describe('readError', () => {
  const body = (status: number, value: unknown) => new Response(JSON.stringify(value), { status })

  it('keeps the code and the string params', async () => {
    const parts = await readError(body(409, { detail: 'd', code: 'nothing_picked', params: { sku: 'A', n: 3 } }))
    expect(parts).toEqual({ detail: 'd', code: 'nothing_picked', params: { sku: 'A' } })
  })

  it('reads an older body without a code, and a body that is not JSON', async () => {
    expect(await readError(body(400, { detail: 'old' }))).toEqual({ detail: 'old', code: null, params: {} })
    const text = await readError(new Response('oops', { status: 502, statusText: 'Bad Gateway' }))
    expect(text).toEqual({ detail: 'Bad Gateway', code: null, params: {} })
  })
})
