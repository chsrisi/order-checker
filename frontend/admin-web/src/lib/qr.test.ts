import { describe, expect, it } from 'vitest'
import { groupCode, qrSvg } from './qr'

describe('qrSvg (T8.3)', () => {
  it('draws an SVG with paths and no text', () => {
    const svg = qrSvg('oc-enroll:1:http://192.168.1.50:8000:ABCD1234')
    expect(svg.startsWith('<svg')).toBe(true)
    expect(svg).toContain('<path')
    expect(svg).not.toContain('ABCD1234')
  })
  it('differs for different text', () => {
    expect(qrSvg('oc-enroll:1:http://a:ABCD1234')).not.toBe(qrSvg('oc-enroll:1:http://a:ABCD1235'))
  })
})

describe('groupCode', () => {
  it('splits an 8-character code in two', () => {
    expect(groupCode('ABCD1234')).toBe('ABCD-1234')
    expect(groupCode('ABC')).toBe('ABC')
  })
})
