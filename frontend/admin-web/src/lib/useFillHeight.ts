import { nextTick, onBeforeUnmount, onMounted, ref, watch, type Ref } from 'vue'

/** The shell's content padding below the page (AppShell, desktop): the `--oc-pad` token (T19.4),
 * 20 px when it isn't set (tests). */
function bottomGap(): number {
  const value = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--oc-pad'))
  return Number.isFinite(value) ? value : 20
}
/** Never squeeze the page below this; the content area then scrolls as before. */
const MIN_HEIGHT = 320

/**
 * The height that makes [el] end at the bottom of the window, in pixels, while [active]; null
 * otherwise. A page uses it to fill the window and scroll inside instead of as a whole. Measured
 * from the element's top, so a banner above it (Shopee IP) is accounted for; remeasured on a
 * window resize and when anything above it changes size.
 */
export function useFillHeight(el: Ref<HTMLElement | null>, active: Ref<boolean>): Ref<number | null> {
  const height = ref<number | null>(null)
  let observer: ResizeObserver | undefined

  function measure() {
    const node = el.value
    if (!active.value || !node) {
      height.value = null
      return
    }
    const top = node.getBoundingClientRect().top
    height.value = Math.max(MIN_HEIGHT, Math.floor(window.innerHeight - top - bottomGap()))
  }

  /** Scrolled content from another tab would shift the top: start from the top of the page. */
  function scrollAncestorsToTop(node: HTMLElement) {
    for (let p = node.parentElement; p; p = p.parentElement) if (p.scrollTop) p.scrollTop = 0
  }

  async function activate() {
    await nextTick()
    if (active.value && el.value) scrollAncestorsToTop(el.value)
    measure()
  }

  onMounted(() => {
    window.addEventListener('resize', measure)
    const parent = el.value?.parentElement
    if (parent && typeof ResizeObserver !== 'undefined') {
      observer = new ResizeObserver(() => measure())
      observer.observe(parent)
    }
    void activate()
  })
  onBeforeUnmount(() => {
    window.removeEventListener('resize', measure)
    observer?.disconnect()
  })
  watch(active, () => void activate())
  return height
}
