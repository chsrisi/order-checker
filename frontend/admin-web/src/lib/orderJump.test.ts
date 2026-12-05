import { describe, expect, it } from 'vitest'
import { findJumpTarget, orderJumpLink } from './orderJump'

describe('order jump', () => {
  it('links to Ongoing with the order number (T15.2)', () => {
    expect(orderJumpLink('260101ABC')).toEqual({ path: '/orders', query: { sn: '260101ABC' } })
  })

  it('finds the marked element once it appears', async () => {
    const root = document.createElement('div')
    document.body.append(root)
    setTimeout(() => {
      const el = document.createElement('div')
      el.dataset.jump = '26"01'
      root.append(el)
    }, 20)
    const found = await findJumpTarget('26"01', 30, root)
    expect(found?.dataset.jump).toBe('26"01')
    root.remove()
  })

  it('gives up when the element never appears', async () => {
    expect(await findJumpTarget('nope', 2)).toBeNull()
  })
})
