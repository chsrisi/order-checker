import { defineStore } from 'pinia'
import { computed } from 'vue'
import { useWorkers } from './workers'
import { assignColors } from '../lib/workerColor'

/**
 * The palette index of each known worker (T15.1, P-92), shared by every card and dot. Loads the
 * worker list once if no page has; without it every name uses the plain hash.
 */
export const useWorkerColors = defineStore('workerColors', () => {
  const workers = useWorkers()
  let requested = false
  function ensure() {
    if (requested || workers.loaded) return
    requested = true
    void workers.load()
  }
  const assigned = computed(() => assignColors(workers.list.map((w) => w.username)))
  return { assigned, ensure }
})
