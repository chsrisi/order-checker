import { afterEach, describe, expect, it } from 'vitest'
import { createApp, defineComponent, h, nextTick, ref } from 'vue'
import { useFillHeight } from './useFillHeight'

describe('useFillHeight', () => {
  let host: HTMLElement
  afterEach(() => host.remove())

  async function mount(top: number, active: boolean) {
    host = document.createElement('div')
    document.body.append(host)
    const on = ref(active)
    let height!: ReturnType<typeof useFillHeight>
    const app = createApp(
      defineComponent({
        setup() {
          const el = ref<HTMLElement | null>(null)
          height = useFillHeight(el, on)
          return () => h('div', { ref: el, 'data-top': top })
        },
      }),
    )
    app.mount(host)
    const node = host.firstElementChild as HTMLElement
    node.getBoundingClientRect = () => ({ top }) as DOMRect
    window.dispatchEvent(new Event('resize'))
    await nextTick()
    return { height, on, app }
  }

  it('ends the element at the bottom of the window, less the shell padding', async () => {
    Object.defineProperty(window, 'innerHeight', { value: 900, configurable: true })
    const { height } = await mount(100, true)
    expect(height.value).toBe(900 - 100 - 20)
  })

  it('is null while inactive, and never below the minimum', async () => {
    Object.defineProperty(window, 'innerHeight', { value: 900, configurable: true })
    const { height, on } = await mount(100, false)
    expect(height.value).toBeNull()
    Object.defineProperty(window, 'innerHeight', { value: 300, configurable: true })
    on.value = true
    await nextTick()
    await nextTick()
    expect(height.value).toBe(320)
  })
})
