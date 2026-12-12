import { ref } from 'vue'
import { api, type Schemas } from '../api'

/**
 * The order-day cut-off (T19.3, P-292): `/meta`'s `order_day_cutoff`, "17:00" until it has
 * loaded or when the server is older. Orders tell themselves whether they are past it
 * (`after_cutoff`); this is only the time the tag names.
 */
const cutoff = ref('17:00')
let loading: Promise<void> | null = null

export function useOrderDayCutoff() {
  loading ??= api()
    .get<Schemas['MetaResponse']>('/meta')
    .then((meta) => {
      if (meta?.order_day_cutoff) cutoff.value = meta.order_day_cutoff
    })
    .catch(() => {
      loading = null // try again next time
    })
  return cutoff
}
