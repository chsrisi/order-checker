import { api, type Schemas } from '../api'
import { currentLanguage, setLanguage, type Lang } from '../i18n'

/**
 * The account menu's Language (T10.9, LQ17): saves to the logged-in account with
 * `PUT /admin/me/language` and switches the screen only when the server took it (P-42). A
 * failure throws and leaves the language as it was, so the account and the screen never disagree.
 */
export async function saveMyLanguage(next: Lang): Promise<void> {
  if (next === currentLanguage()) return
  const saved = await api().put<Schemas['UserResponse']>('/admin/me/language', { language: next })
  setLanguage(saved.language)
}
