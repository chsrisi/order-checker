import { afterEach, describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { nextTick } from 'vue'
import { followPageTitle, pageTitle } from './pageTitle'
import { setLanguage } from '../i18n'

describe('page title', () => {
  afterEach(() => setLanguage('en'))

  it('is "Bakingholic Console" on the Dashboard; a page and its app elsewhere', () => {
    expect(pageTitle('production')).toBe('Bakingholic Console')
    expect(pageTitle('production', { label: 'Orders', category: 'Order Checker' })).toBe('Orders · Order Checker')
    expect(pageTitle('production', { label: 'Server', category: null })).toBe('Server · Bakingholic Console')
  })

  it('gets a (dev) suffix for any other environment', () => {
    expect(pageTitle('development')).toBe('Bakingholic Console (dev)')
    expect(pageTitle('staging', { label: 'Logs', category: 'Admin' })).toBe('Logs · Admin (dev)')
  })

  it('stays without the suffix when the environment is unknown', () => {
    expect(pageTitle(undefined)).toBe('Bakingholic Console')
    expect(pageTitle('', { label: 'Orders', category: 'Order Checker' })).toBe('Orders · Order Checker')
  })

  it('follows the route and the language', async () => {
    const stub = { render: () => null }
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [
        { path: '/', name: 'dashboard', component: stub, meta: { titleKey: 'nav.dashboard' } },
        { path: '/orders', name: 'orders', component: stub, meta: { titleKey: 'nav.orders' } },
        { path: '/warehouse', name: 'stock', component: stub, meta: { titleKey: 'nav.stock' } },
      ],
    })
    followPageTitle(router)
    await router.push('/')
    await nextTick()
    expect(document.title).toBe('Bakingholic Console')
    await router.push('/orders')
    await nextTick()
    expect(document.title).toBe('Orders · Order Checker')
    await router.push('/warehouse')
    setLanguage('id')
    await nextTick()
    expect(document.title).toBe('Stok & cari barang · WMS')
  })
})
