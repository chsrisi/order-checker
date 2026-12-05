import { api, type Schemas } from '../api'

export const BASE_TITLE = 'Order Checker Console'

/** The browser title: anything but a production server gets a "(dev)" suffix. */
export function pageTitle(appEnv: string | null | undefined): string {
  return appEnv && appEnv !== 'production' ? `${BASE_TITLE} (dev)` : BASE_TITLE
}

/** Sets the title from the server's environment (public /meta). On failure the plain title stays. */
export async function applyPageTitle(): Promise<void> {
  try {
    const meta = await api().get<Schemas['MetaResponse']>('/meta')
    document.title = pageTitle(meta.app_env)
  } catch {
    // Server unreachable: keep the title from index.html.
  }
}
