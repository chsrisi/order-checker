import { describe, expect, it } from 'vitest'
import { allPages, appHome, appOf, groups } from './nav'

describe('navigation', () => {
  it('groups Orders and Tasks under Operations, and has no BOM page', () => {
    expect(groups.map((g) => [g.label, g.pages.map((p) => p.label)])).toEqual([
      ['Administration', ['Workers', 'Devices', 'Settings']],
      ['Operations', ['Orders', 'Tasks']],
      ['Warehouse', ['Stock & finder', 'Import']],
      ['CRM', ['Customers', 'Chats']],
      ['Dev', ['Accounts', 'Marketplaces', 'Logs', 'Audit log']],
    ])
    expect(allPages.find((p) => p.name === 'tasks')?.path).toBe('/tasks')
    expect(allPages.some((p) => p.name === 'bom')).toBe(false)
  })

  it('puts every page in an app for the top bar (T19.7); the Dashboard is in all of them', () => {
    expect(groups.map((g) => [g.key, g.app])).toEqual([
      ['administration', 'admin'],
      ['operations', 'oc'],
      ['warehouse', 'wms'],
      ['crm', 'crm'],
      ['dev', 'admin'],
    ])
    expect(appOf('dashboard')).toBe('all')
    expect(appOf('about')).toBe('all')
    expect(appOf('orders')).toBe('oc')
    expect(appOf('devMarketplaces')).toBe('admin')
  })

  it("an app's tile leads to its first page the account may open", () => {
    const all = () => true
    expect(appHome('oc', all)?.name).toBe('orders')
    expect(appHome('admin', all)?.name).toBe('workers')
    expect(appHome('crm', all)?.name).toBe('crmCustomers')
    // Import needs warehouse.import; Stock does not
    expect(appHome('wms', (p) => p !== 'warehouse.import')?.name).toBe('stock')
  })

  it('CRM is parked: placeholders with no release, not pages of the classic admin', () => {
    const crm = groups.find((g) => g.key === 'crm')!
    expect(crm.pages.every((p) => p.parked && !p.ready && !p.classic)).toBe(true)
  })
})
