import { t } from '../i18n'

/**
 * Dev → Marketplaces: how long an authorization or a token still lasts, from the server's days
 * left (a fraction for less than a day): "11 days left", "3 hours left", "40 minutes left",
 * "expired"; "—" when unknown. One wording for every marketplace card.
 */
export function leftText(days: number | null | undefined): string {
  if (days === null || days === undefined) return '—'
  if (days <= 0) return t('devMarketplaces.expired')
  const minutes = Math.floor(days * 24 * 60)
  const unit =
    days >= 1
      ? t('order.left.days', { count: Math.floor(days) })
      : minutes >= 60
        ? t('order.left.hours', { count: Math.floor(minutes / 60) })
        : t('order.left.minutes', { count: Math.max(1, minutes) })
  return t('devMarketplaces.left', { left: unit })
}
