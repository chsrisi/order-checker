import { afterEach, describe, expect, it } from 'vitest'
import { id } from './id'
import { en } from './en'
import { asLang, DEFAULT_LANG, languageName, setLanguage, t, translate, useLanguage, type Key } from '.'
import { KNOWN_STATUSES, statusLabel } from '../lib/orders'
import { groups } from '../nav'

const placeholders = (text: string) => [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort()
const forms = (entry: string | { one: string; other: string }) => (typeof entry === 'string' ? [entry] : [entry.one, entry.other])

describe('dictionaries', () => {
  it('have the same keys (the types check this too)', () => {
    expect(Object.keys(en).sort()).toEqual(Object.keys(id).sort())
  })

  it('fill the same placeholders in both languages', () => {
    const names = (entry: string | { one: string; other: string }) => [...new Set(placeholders(forms(entry).join(' ')))].join()
    const mismatched = (Object.keys(id) as Key[]).filter((key) => names(id[key]) !== names(en[key]))
    expect(mismatched).toEqual([])
  })

  it('give no text empty, and Indonesian one form (it has no plural)', () => {
    for (const key of Object.keys(id) as Key[]) {
      expect(typeof id[key], key).toBe('string')
      for (const form of forms(en[key])) expect(form.trim(), key).not.toBe('')
      expect((id[key] as string).trim(), key).not.toBe('')
    }
  })

  it('keep a Close button "Close" in both languages (V2_LOCALIZATION_DELTA LQ6, round 2)', () => {
    expect(id['common.close']).toBe('Close')
    expect(en['common.close']).toBe('Close')
  })

  it('say "Tutup" when Close is part of a longer label (round 3)', () => {
    expect(translate('id', 'close.all', { n: 12 })).toBe('Tutup semua 12 scan…')
    expect(translate('en', 'close.all', { n: 12 })).toBe('Close all 12 scans…')
    expect(translate('id', 'close.confirm', { n: 2, count: 2 })).toBe('Tutup 2 scan')
  })

  it('keep the maintainer-only words in English (round 3)', () => {
    for (const key of ['nav.dashboard', 'device.action.approve', 'loginRequest.approve'] as const) {
      expect(id[key], key).toBe(en[key])
    }
    expect(id['device.action.revoke']).toBe('Revoke…')
  })
})

describe('t', () => {
  afterEach(() => setLanguage('en'))

  it('fills placeholders and picks the English plural by count', () => {
    expect(translate('en', 'history.noun.days', { n: 1, count: 1 })).toBe('1 day')
    expect(translate('en', 'history.noun.days', { n: 3, count: 3 })).toBe('3 days')
    expect(translate('id', 'history.noun.days', { n: 3, count: 3 })).toBe('3 hari')
    expect(translate('en', 'device.done.approved', { name: 'MT67-2' })).toBe('MT67-2 approved')
  })

  it('follows the chosen language', () => {
    setLanguage('id')
    expect(t('nav.orders')).toBe('Pesanan')
    expect(groups[0]?.pages[1]?.label).toBe('Pekerja')
    setLanguage('en')
    expect(t('nav.orders')).toBe('Orders')
  })
})

describe('language choice', () => {
  afterEach(() => {
    localStorage.clear()
    useLanguage().lang.value = 'en'
  })

  it('is Indonesian by default and for anything but "en" (P-40)', () => {
    expect(DEFAULT_LANG).toBe('id')
    expect(asLang('en')).toBe('en')
    for (const value of ['id', undefined, null, 'fr', 1]) expect(asLang(value)).toBe('id')
    expect(languageName('id')).toBe('Bahasa Indonesia')
  })

  it('is not kept per browser (LQ20: the account holds it)', () => {
    localStorage.clear()
    localStorage.setItem('oc.console.language', 'en')
    setLanguage('id')
    expect(localStorage.getItem('oc.console.language')).toBe('en') // neither written nor removed
    setLanguage('en')
    expect(localStorage.length).toBe(1)
  })

  it('names the navigation in the chosen language', () => {
    setLanguage('id')
    expect(groups.map((g) => [g.label, g.pages.map((p) => p.label)])).toEqual([
      ['Administrasi', ['Ringkasan', 'Pekerja', 'Perangkat', 'Pengaturan']],
      ['Operasional', ['Ringkasan', 'Pesanan', 'Tugas']],
      ['Gudang', ['Ringkasan', 'Stok & cari barang', 'Impor', 'Label']],
      ['CRM', ['Ringkasan']],
      ['Dev', ['Akun', 'Marketplace', 'Log', 'Log audit']],
    ])
  })
})

describe('order statuses', () => {
  afterEach(() => setLanguage('en'))

  it('use the maintainer’s labels (LQ6) and the accepted defaults (LQ10)', () => {
    setLanguage('id')
    expect(Object.fromEntries(KNOWN_STATUSES.map((s) => [s, statusLabel(s)]))).toEqual({
      READY_TO_SHIP: 'Perlu diproses',
      PROCESSED: 'Telah diproses',
      SHIPPED: 'Dikirim',
      COMPLETED: 'Selesai',
      CANCELLED: 'Pembatalan',
      UNPAID: 'Belum bayar',
      RETRY_SHIP: 'Kirim ulang',
      TO_CONFIRM_RECEIVE: 'Menunggu diterima',
      IN_CANCEL: 'Dalam pembatalan',
      TO_RETURN: 'Pengembalian',
    })
  })

  it('title-case a status not in the table, in both languages', () => {
    expect(statusLabel('READY_TO_SHIP')).toBe('Ready to ship')
    expect(statusLabel('SOME_NEW_STATUS')).toBe('Some New Status')
    setLanguage('id')
    expect(statusLabel('SOME_NEW_STATUS')).toBe('Some New Status')
  })
})
