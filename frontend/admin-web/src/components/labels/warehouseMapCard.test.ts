import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createApp, h, type App } from 'vue'
import { createPinia } from 'pinia'
import { NMessageProvider } from 'naive-ui'
import WarehouseMapCard from './WarehouseMapCard.vue'
import { useLabels } from '../../stores/labels'
import type { LabelConfig } from '../../lib/labels'

const post = vi.fn()
vi.mock('../../api', () => ({ api: () => ({ post, get: async () => [] }) }))

let host: HTMLElement
let app: App
function mount(printing: LabelConfig['printing']) {
  const pinia = createPinia()
  host = document.createElement('div')
  document.body.append(host)
  app = createApp({ render: () => h(NMessageProvider, () => h(WarehouseMapCard)) })
  app.use(pinia)
  useLabels(pinia).config = { types: [], layouts: [], stocks: [], fields: {}, printing }
  app.mount(host)
}
const button = (id: string) => host.querySelector<HTMLButtonElement>(`[data-testid="${id}"]`)!

describe('the A4 warehouse map (LABEL_PRINTING_DELTA D36)', () => {
  beforeEach(() => post.mockReset().mockResolvedValue({ mode: 'cups', job_id: 'epson-3', pages: 2 }))
  afterEach(() => {
    app.unmount()
    host.remove()
  })

  it('prints both walls by default', async () => {
    mount('cups')
    button('map-print').click()
    await vi.waitFor(() => expect(post).toHaveBeenCalledWith('/admin/labels/map/print', { wall: 'both', copies: 1 }))
  })

  it('still downloads while printing is off', () => {
    mount('off')
    expect(button('map-print').disabled).toBe(true)
    expect(button('map-download').disabled).toBe(false)
  })
})
