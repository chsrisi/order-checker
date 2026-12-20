import { describe, expect, it } from 'vitest'
import { allPages, appHome, appOf, groups, overviewPages } from './nav'

describe('navigation', () => {
  it('groups Orders and Tasks under Operations, and has no BOM page', () => {
    expect(groups.map((g) => [g.label, g.pages.map((p) => p.label)])).toEqual([
      ['Administration', ['Overview', 'Workers', 'Devices', 'Settings']],
      ['Operations', ['Overview', 'Orders', 'Tasks']],
      ['Warehouse', ['Overview', 'Stock & finder', 'Import', 'Labels']],
      ['CRM', ['Overview']],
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

  it("an app's tile leads to its overview (step 20, P-296)", () => {
    const all = () => true
    expect(appHome('oc', all)?.path).toBe('/overview/oc')
    expect(appHome('wms', all)?.path).toBe('/overview/wms')
    expect(appHome('crm', all)?.path).toBe('/overview/crm')
    expect(appHome('admin', all)?.path).toBe('/overview/admin')
  })

  it('overviews are first in their groups, Dev has none, CRM holds its overview alone', () => {
    for (const g of groups) {
      const overviews = g.pages.filter((p) => p.overview)
      expect(overviews.length, g.key).toBe(g.key === 'dev' ? 0 : 1)
      if (overviews.length) expect(g.pages[0]?.overview, g.key).toBe(true)
    }
    expect(groups.find((g) => g.key === 'crm')!.pages.map((p) => p.name)).toEqual(['overviewCrm'])
    expect(appOf('overviewAdmin')).toBe('admin')
  })

  it("an overview lists its own group's other pages the account may open; Admin's not Dev's", () => {
    const all = () => true
    expect(overviewPages('oc', all).map((p) => p.name)).toEqual(['orders', 'tasks'])
    expect(overviewPages('admin', all).map((p) => p.name)).toEqual(['workers', 'devices', 'settings'])
    expect(overviewPages('wms', (p) => p !== 'warehouse.import').map((p) => p.name)).toEqual(['stock', 'labels'])
    expect(overviewPages('wms', (p) => p !== 'labels.print').map((p) => p.name)).toEqual(['stock', 'import'])
    expect(overviewPages('crm', all)).toEqual([])
  })
})
