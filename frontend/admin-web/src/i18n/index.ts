import { ref } from 'vue'
import { id, type Dict, type Entry } from './id'
import { en } from './en'

/**
 * The console's language (V2_LOCALIZATION_DELTA LQ1, LQ2, LQ5; IMPLEMENTATION_PLAN T10.5):
 * Indonesian by default, English from the account menu, kept per browser like the theme (P-37).
 * `id.ts` holds every key; `en.ts` is typed against it, so a missing or extra key fails vue-tsc.
 */
export type Lang = 'id' | 'en'
export type Key = keyof Dict
export type Params = Record<string, string | number>

export const LANG_KEY = 'oc.console.language'
export const DEFAULT_LANG: Lang = 'id'
/** Each language named in itself, so it is found whichever language is on. */
export const languages: Array<{ key: Lang; label: string }> = [
  { key: 'id', label: 'Bahasa Indonesia' },
  { key: 'en', label: 'English' },
]
const dicts: Record<Lang, Dict> = { id, en }

export function readLanguage(): Lang {
  try {
    return localStorage.getItem(LANG_KEY) === 'en' ? 'en' : DEFAULT_LANG
  } catch {
    return DEFAULT_LANG
  }
}

export function saveLanguage(next: Lang) {
  try {
    if (next === DEFAULT_LANG) localStorage.removeItem(LANG_KEY)
    else localStorage.setItem(LANG_KEY, next)
  } catch {
    // Storage blocked: the choice lasts until the page reloads.
  }
}

const lang = ref<Lang>(readLanguage())

/** Shared state: App.vue applies it (Naive UI locale, `<html lang>`), the account menu changes it. */
export function useLanguage() {
  return { lang, setLanguage }
}

export function setLanguage(next: Lang) {
  lang.value = next
  saveLanguage(next)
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
