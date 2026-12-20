import { computed, ref } from 'vue'
import { t } from '../i18n'

/**
 * Console size (IMPLEMENTATION_PLAN T19.4, P-293; CONSOLE_COMPACT_DELTA rounds 1 and 3): how
 * large everything is drawn, kept per browser like the theme: Small (80 %, what the operations
 * monitor needed, round 1; the default on a desktop), Medium (90 %, the default on a phone),
 * Large (100 %, the size before).
 */
export type SizeMode = 80 | 90 | 100
export const SIZE_KEY = 'oc.console.size'
export const DEFAULT_SIZE: SizeMode = 80
/** Phones (below 768 px when the console loads) start at Medium. */
export const PHONE_DEFAULT_SIZE: SizeMode = 90

/** The size until one is chosen: Medium on a phone, Small on a desktop. */
export function defaultSize(): SizeMode {
  try {
    return window.matchMedia?.('(max-width: 767px)').matches ? PHONE_DEFAULT_SIZE : DEFAULT_SIZE
  } catch {
    return DEFAULT_SIZE
  }
}
/** Small, Medium, Large (delta round 4); a value stored before (70) reads as the default. */
export const sizeModes: { value: SizeMode; labelKey: 'size.small' | 'size.medium' | 'size.large' }[] = [
  { value: 80, labelKey: 'size.small' },
  { value: 90, labelKey: 'size.medium' },
  { value: 100, labelKey: 'size.large' },
]

export function readSize(): SizeMode {
  try {
    const raw = Number(localStorage.getItem(SIZE_KEY))
    return sizeModes.some((m) => m.value === raw) ? (raw as SizeMode) : defaultSize()
  } catch {
    return defaultSize()
  }
}

export function saveSize(size: SizeMode) {
  try {
    if (size === defaultSize()) localStorage.removeItem(SIZE_KEY)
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

/** The account menu's *Size* entries, the current one ticked (AppShell). */
export function sizeMenuOptions(current: SizeMode): { key: string; label: string }[] {
  return sizeModes.map((m) => ({ key: `size:${m.value}`, label: `${current === m.value ? '✓ ' : ''}${t(m.labelKey)} (${m.value} %)` }))
}
