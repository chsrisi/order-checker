import { describe, expect, it } from 'vitest'
import { displayLocation, displayLocations, labelIndex, labelOf, locationFromInput, type Layout } from './locations'

const layout = (rule: 'exact' | 'prefix' = 'exact'): Layout => ({
  version: 2,
  locationRule: rule,
  floors: [
    {
      index: 2,
      name: 'Lantai 2',
      regions: [
        { id: 'L2-203', kind: 'cluster', name: '203', locations: ['203'], label: 'L2 Cluster 1' },
        { id: 'L2-210', kind: 'cluster', name: '210', locations: ['210', '210B'], label: 'L2 Rak besar' },
        { id: 'L2-cluster-1', kind: 'cluster', name: null, locations: [], label: null },
        { id: 'L2-lift', kind: 'lift', name: 'Lift' },
      ],
    },
  ],
})

describe('location labels (T13.7, MQ11)', () => {
  const index = labelIndex(layout())

  it('shows the label with the id, or the id alone', () => {
    expect(displayLocation('203', index)).toBe('L2 Cluster 1 · 203')
    expect(displayLocation('210b', index)).toBe('L2 Rak besar · 210b')
    expect(displayLocation('999', index)).toBe('999')
    expect(displayLocation('203', null)).toBe('203')
    expect(displayLocations('203, 999,210', index)).toBe('L2 Cluster 1 · 203, 999, L2 Rak besar · 210')
    expect(labelOf(null, index)).toBeNull()
  })

  it('matches prefixes only under the prefix rule, longest first', () => {
    expect(labelOf('203-2', index)).toBeNull()
    const prefix = labelIndex(layout('prefix'))
    expect(labelOf('203-2', prefix)).toBe('L2 Cluster 1')
    expect(labelOf('210B-1', prefix)).toBe('L2 Rak besar')
  })

  it('turns typed text into an id: id first, then label, else as typed (MQ11c)', () => {
    expect(locationFromInput(' 203 ', index)).toBe('203')
    expect(locationFromInput('l2   cluster 1', index)).toBe('203')
    expect(locationFromInput('L2 RAK BESAR', index)).toBe('210')
    expect(locationFromInput('Gudang belakang', index)).toBe('Gudang belakang')
    expect(locationFromInput(' L2 Cluster 1 ', null)).toBe('L2 Cluster 1')
  })
})
