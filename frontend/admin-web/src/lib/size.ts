import { computed, ref } from 'vue'

/**
 * Console size (IMPLEMENTATION_PLAN T19.4, P-293; CONSOLE_COMPACT_DELTA rounds 1 and 3): how
 * large everything is drawn, kept per browser like the theme. 80 % is what the operations
 * monitor needed (round 1) and the default; 100 % is the size the console had before.
 */
export type SizeMode = 70 | 80 | 90 | 100
export const SIZE_KEY = 'oc.console.size'
export const DEFAULT_SIZE: SizeMode = 80
export const sizeModes: SizeMode[] = [70, 80, 90, 100]

export function readSize(): SizeMode {
  try {
    const raw = Number(localStorage.getItem(SIZE_KEY))
    return (sizeModes as number[]).includes(raw) ? (raw as SizeMode) : DEFAULT_SIZE
  } catch {
    return DEFAULT_SIZE
  }
}

export function saveSize(size: SizeMode) {
  try {
    if (size === DEFAULT_SIZE) localStorage.removeItem(SIZE_KEY)
    else localStorage.setItem(SIZE_KEY, String(size))
  } catch {
    // Storage blocked: the choice lasts until the page reloads.
  }
}

const size = ref<SizeMode>(readSize())

/** Shared state: App.vue applies it, the account menu changes it. */
export function useSize() {
  const factor = computed(() => size.value / 100)
  function setSize(next: SizeMode) {
    size.value = next
    saveSize(next)
  }
  return { size, factor, setSize }
}
