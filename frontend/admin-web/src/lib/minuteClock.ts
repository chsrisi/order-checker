import { ref } from 'vue'

/**
 * One clock for every order card (the ship-by countdown, the next-day rule; T19.3 follow-up):
 * the current time, refreshed every 30 s once something reads it. One timer, however many cards.
 */
const now = ref(new Date())
let timer: ReturnType<typeof setInterval> | undefined

export function useMinuteClock() {
  timer ??= setInterval(() => (now.value = new Date()), 30_000)
  return now
}
