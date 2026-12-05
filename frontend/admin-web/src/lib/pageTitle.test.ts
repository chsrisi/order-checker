import { describe, expect, it } from 'vitest'
import { pageTitle } from './pageTitle'

describe('page title', () => {
  it('is plain for production', () => {
    expect(pageTitle('production')).toBe('Order Checker Console')
  })

  it('gets a (dev) suffix for any other environment', () => {
    expect(pageTitle('development')).toBe('Order Checker Console (dev)')
    expect(pageTitle('staging')).toBe('Order Checker Console (dev)')
  })

  it('stays plain when the environment is unknown', () => {
    expect(pageTitle(undefined)).toBe('Order Checker Console')
    expect(pageTitle('')).toBe('Order Checker Console')
  })
})
