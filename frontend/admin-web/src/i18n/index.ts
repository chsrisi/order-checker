import { ref } from 'vue'
import { id, type Dict, type Entry } from './id'
import { en } from './en'

/**
 * The console's language (V2_LOCALIZATION_DELTA LQ1, LQ2, LQ5, LQ15-LQ20; IMPLEMENTATION_PLAN
 * T10.5, T10.9): Indonesian by default and whenever nobody is logged in (the login page, after
 * logout); once logged in, the account's language from the access token's `lang` claim. Nothing
 * is kept per browser (LQ20): the session store sets it, the account menu saves it to the account.
 * `id.ts` holds every key; `en.ts` is typed against it, so a missing or extra key fails vue-tsc.
 */
export type Lang = 'id' | 'en'
export type Key = keyof Dict
export type Params = Record<string, string | number>

export const DEFAULT_LANG: Lang = 'id'
/** Each language named in itself, so it is found whichever language is on. */
export const languages: Array<{ key: Lang; label: string }> = [
  { key: 'id', label: 'Bahasa Indonesia' },
  { key: 'en', label: 'English' },
]
const dicts: Record<Lang, Dict> = { id, en }

/** A token or server value as a language: anything but `en` (missing, unknown) is Indonesian (P-40). */
export function asLang(value: unknown): Lang {
  return value === 'en' ? 'en' : DEFAULT_LANG
}

/** [key]'s name in itself ("Bahasa Indonesia", "English"). */
export function languageName(key: Lang): string {
  return languages.find((l) => l.key === key)?.label ?? key
}

const lang = ref<Lang>(DEFAULT_LANG)

/** Shared state: App.vue applies it (Naive UI locale, `<html lang>`), the session store sets it. */
export function useLanguage() {
  return { lang, setLanguage }
}

/** Switches the screen's language now; every `t()` in a template or `computed` follows. */
export function setLanguage(next: Lang) {
  lang.value = next
}

export function currentLanguage(): Lang {
  return lang.value
}

function pick(entry: Entry, params?: Params): string {
  if (typeof entry === 'string') return entry
  const count = Number(params?.count)
  return count === 1 ? entry.one : entry.other
}

/** The text of [key] in [language] (default: the current one), `{name}` filled from [params]. */
export function translate(language: Lang, key: Key, params?: Params): string {
  const text = pick(dicts[language][key], params)
  return params ? text.replace(/\{(\w+)\}/g, (all, name: string) => (name in params ? String(params[name]) : all)) : text
}

/**
 * The text of [key] in the current language. Reads the language ref, so a template or a
 * `computed` that calls it updates when the language changes.
 */
export function t(key: Key, params?: Params): string {
  return translate(lang.value, key, params)
}
