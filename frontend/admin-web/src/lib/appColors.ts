import type { AppKey } from '../nav'

/** Each app's colour, per theme (T19.7, the prototype's values): the top bar's tiles and strip,
 * the Dashboard's cards. `off`: a tile that isn't lit. */
export const APP_COLORS: Record<'light' | 'dark', Record<AppKey | 'off', string>> = {
  light: { oc: 'rgb(24, 160, 88)', wms: 'rgb(32, 112, 204)', crm: 'rgb(164, 55, 58)', admin: 'rgb(222, 166, 18)', off: 'rgb(178, 182, 188)' },
  dark: { oc: 'rgb(54, 180, 110)', wms: 'rgb(92, 158, 238)', crm: 'rgb(206, 84, 88)', admin: 'rgb(238, 190, 64)', off: 'rgba(255, 255, 255, 0.28)' },
}
