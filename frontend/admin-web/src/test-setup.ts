import { useLanguage } from './i18n'

// Tests read English so their assertions stay readable (like the Android `.en` helper); the
// Indonesian default and the switch are tested in i18n.test.ts and time.test.ts.
useLanguage().lang.value = 'en'
