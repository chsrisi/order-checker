import { describe, expect, it, vi } from 'vitest'
import { createApp, defineComponent, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { NDialogProvider, NMessageProvider } from 'naive-ui'

/**
 * Devices → Enroll a device is the page's main action, so it is a solid primary button like
 * Workers' "New worker" and Tasks' "New task" (acceptance 2026-12-05: it was `secondary`, a pale
 * tint no other screen used).
 */
vi.mock('../api', () => ({ api: () => ({ get: async () => [] }) }))

describe('Devices', () => {
  it('shows Enroll a device as a solid primary button', async () => {
    window.matchMedia = ((query: string) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {} })) as unknown as typeof window.matchMedia
    const view = (await import('./DevicesView.vue')).default
    const host = document.createElement('div')
    document.body.append(host)
    createApp(defineComponent({ render: () => h(NMessageProvider, () => h(NDialogProvider, () => h(view))) }))
      .use(createPinia())
      .mount(host)
    await nextTick()
    const button = host.querySelector('[data-test="enroll"]')!
    expect(button.className).toContain('n-button--primary-type')
    expect(button.className).not.toContain('n-button--secondary')
    host.remove()
  })
})
