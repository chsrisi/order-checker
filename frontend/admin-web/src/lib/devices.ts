import type { Schemas } from '../api'
import { parseUtc } from './time'
import { deviceName } from './workers'
import { t, type Key } from '../i18n'

/** Device actions and the worker switch in the console (T8.6, V2_UX §2.8). */

type Device = Schemas['AdminDeviceResponse']
type Worker = Schemas['UserResponse']
export type SwitchMode = 'direct' | 'preselect'
export type DeviceAction = 'approve' | 'switch' | 'cancel' | 'logout' | 'rename' | 'settings' | 'updateNow' | 'reloadConfig' | 'revoke'

/** How long a collected switch stays on the card; failures stay longer (P-26 brief, point 4). */
export const COLLECTED_SHOWN_MS = 60_000
export const FAILURE_SHOWN_MS = 10 * 60_000

export { deviceName }

/** ● Online · worker, ◐ Logged out but reachable (polled within 30 s, P-27), ○ Offline. */
export function presence(d: Device): { kind: 'online' | 'reachable' | 'offline'; text: string } {
  if (d.online) return { kind: 'online', text: t('device.online', { who: d.current_username ?? '—' }) }
  if (d.reachable) return { kind: 'reachable', text: t('device.reachable') }
  return { kind: 'offline', text: t('device.offline') }
}

const STATUS_KEYS = { pending: 'device.status.pending', active: 'device.status.active', revoked: 'device.status.revoked' } as const

/** The trust status in words; an unknown value is shown as it came. */
export function deviceStatusLabel(status: string): string {
  return status in STATUS_KEYS ? t(STATUS_KEYS[status as keyof typeof STATUS_KEYS]) : status
}

/** "Update token: yes / no" (T8.2, P-72); null for a revoked device, which can't hold one. */
export function updateTokenText(d: Device): string | null {
  if (d.status === 'revoked') return null
  return t(d.has_update_token ? 'device.updateToken.yes' : 'device.updateToken.no')
}

const LABELS = {
  approve: 'device.action.approve',
  switch: 'device.action.switch',
  cancel: 'device.action.cancel',
  logout: 'device.action.logout',
  rename: 'device.action.rename',
  settings: 'device.action.settings',
  updateNow: 'device.action.updateNow',
  reloadConfig: 'device.action.reloadConfig',
  revoke: 'device.action.revoke',
} as const satisfies Record<DeviceAction, string>

/** The row's button and its ⋯ menu, per status (V2_UX §2.8 table). */
export function actionsFor(d: Device): { primary: DeviceAction | null; menu: { key: DeviceAction; label: string }[] } {
  const item = (key: DeviceAction) => ({ key, label: t(LABELS[key]) })
  if (d.status === 'revoked') return { primary: null, menu: [] }
  const waiting = d.assignment != null
  if (d.status === 'pending') {
    return { primary: waiting ? 'cancel' : 'approve', menu: [waiting ? 'approve' : 'switch', 'rename', 'settings', 'updateNow', 'revoke'].map((k) => item(k as DeviceAction)) }
  }
  return {
    primary: waiting ? 'cancel' : 'switch',
    menu: [...(waiting ? (['switch'] as const) : []), 'logout', 'rename', 'settings', 'updateNow', 'reloadConfig', 'revoke'].map((k) => item(k as DeviceAction)),
  }
}

export function actionLabel(action: DeviceAction): string {
  return t(LABELS[action])
}

/** "9:41" */
export function formatLeft(seconds: number): string {
  const s = Math.max(0, Math.ceil(seconds))
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

export type SwitchState =
  | { kind: 'waiting'; text: string; secondsLeft: number }
  | { kind: 'collected' | 'expired' | 'invalid'; text: string }

/**
 * The waiting switch, or what happened to the last one while it is still worth showing. Another
 * admin's switch names that admin, so a replaced switch is visible on the card (last one wins).
 */
export function switchState(d: Device, now: Date, me: string | null = null): SwitchState | null {
  const a = d.assignment
  if (a) {
    const secondsLeft = (parseUtc(a.expires_at).getTime() - now.getTime()) / 1000
    const who = me && a.admin !== me ? t('device.switch.byOther', { admin: a.admin }) : t('device.switch.self')
    return { kind: 'waiting', text: t('device.switch.waiting', { who, username: a.username, left: formatLeft(secondsLeft) }), secondsLeft }
  }
  const last = d.last_assignment
  if (!last) return null
  const age = now.getTime() - parseUtc(last.at).getTime()
  switch (last.outcome) {
    case 'collected':
      if (age > COLLECTED_SHOWN_MS) return null
      return {
        kind: 'collected',
        text:
          last.mode === 'direct'
            ? t('device.switch.loggedInBy', { username: last.username, admin: last.admin })
            : t('device.switch.selected', { username: last.username }),
      }
    case 'expired':
      if (age > FAILURE_SHOWN_MS) return null
      return { kind: 'expired', text: t('device.switch.expired', { username: last.username }) }
    case 'invalid':
      if (age > FAILURE_SHOWN_MS) return null
      return {
        kind: 'invalid',
        text: t('device.switch.invalid', { username: last.username }),
      }
    default:
      return null // replaced: the new switch shows; cancelled: the admin did it
  }
}

export type PickerRow = { username: string; here: boolean; elsewhere: string[] }

/** Client workers for the switch dialog: filtered, sorted, marked "on this device" / "also on …". */
export function pickerRows(workers: Worker[], devices: Device[], target: Device, query: string): PickerRow[] {
  const q = query.trim().toLowerCase()
  return workers
    .filter((w) => !q || w.username.toLowerCase().includes(q))
    .sort((a, b) => a.username.localeCompare(b.username))
    .map((w) => ({
      username: w.username,
      here: target.current_username === w.username,
      elsewhere: devices
        .filter((d) => d.id !== target.id && d.status !== 'revoked' && d.online && d.current_username === w.username)
        .map(deviceName),
    }))
}

/** The dialog's line that says exactly what happens. */
export function switchSummary(target: Device, username: string | null, mode: SwitchMode): string {
  if (!username) return t('device.summary.choose')
  const name = deviceName(target)
  const parts: string[] = []
  if (target.online && target.current_username) parts.push(t('device.summary.loggedOut', { current: target.current_username, name }))
  parts.push(t(mode === 'direct' ? 'device.summary.direct' : 'device.summary.preselect', { username }))
  if (!target.online && !target.reachable) parts.push(t('device.summary.offline', { name }))
  return parts.join(' ')
}

/** Direct needs an approved device (W2). */
export function directAllowed(d: Device): boolean {
  return d.status === 'active'
}

/** The settings pushed to a device (T8.5, P-73), as the console's form edits them. Empty or
 * "default" means "not pushed": the device keeps its own value. */
export type DeviceConfigBody = Schemas['DeviceConfigSettings']
export type ConfigForm = {
  primary: string
  fallback: string
  scanInput: 'default' | 'wedge' | 'camera'
  scanSuffix: 'default' | 'enter' | 'tab'
  /** The Finder map on this device (T13.8, P-91). */
  map: 'default' | 'on' | 'off'
}

const ADDRESS = /^https?:\/\/[^\s/?#]+\/?$/

export function configForm(d: Device): ConfigForm {
  const c = d.config
  return {
    primary: c?.server_profile?.primary ?? '',
    fallback: c?.server_profile?.fallback ?? '',
    scanInput: c?.scan_input ?? 'default',
    scanSuffix: c?.scan_suffix ?? 'default',
    map: c?.warehouse_map == null ? 'default' : c.warehouse_map ? 'on' : 'off',
  }
}

/** The PUT body, or an error key: the fallback needs a primary, addresses are http(s) without a path. */
export function configBody(f: ConfigForm): { body: DeviceConfigBody } | { error: Key } {
  const primary = f.primary.trim()
  const fallback = f.fallback.trim()
  if (fallback && !primary) return { error: 'device.settings.needPrimary' }
  for (const a of [primary, fallback]) if (a && !ADDRESS.test(a)) return { error: 'device.settings.badAddress' }
  const body: DeviceConfigBody = {}
  if (primary) body.server_profile = { primary, fallback: fallback || null }
  if (f.scanInput !== 'default') body.scan_input = f.scanInput
  if (f.scanSuffix !== 'default') body.scan_suffix = f.scanSuffix
  if (f.map !== 'default') body.warehouse_map = f.map === 'on'
  return { body }
}

/** The scan input pushed to the device, for the Devices list (step 23, delta Q4); null when the
 * device decides (the console doesn't know the device's own choice). */
export function scanInputLabel(d: Device): string | null {
  const v = d.config?.scan_input
  return v === 'camera' ? t('device.settings.camera') : v === 'wedge' ? t('device.settings.wedge') : null
}

export type CommandKind = 'update_now' | 'refresh_config'
export type CommandState = { kind: 'waiting' | 'done' | 'failed'; text: string }

const COMMAND_KEYS = { update_now: 'device.command.updateNow', refresh_config: 'device.command.reloadConfig' } as const

/**
 * The device's waiting commands, or how the last one ended while it is worth showing (T8.4b):
 * "Update now: waiting for the device", "… done (up_to_date)", "… failed (…)". A cancel is the
 * admin's own doing and is not shown.
 */
export function commandStates(d: Device, now: Date): CommandState[] {
  const waiting = (d.commands ?? []).map((c) => ({
    kind: 'waiting' as const,
    text: t('device.command.waiting', { command: t(COMMAND_KEYS[c.kind]) }),
  }))
  const last = d.last_command
  if (!last || last.outcome === 'cancelled' || waiting.length) return waiting
  const age = now.getTime() - parseUtc(last.at).getTime()
  if (age > (last.outcome === 'done' ? COLLECTED_SHOWN_MS : FAILURE_SHOWN_MS)) return []
  const command = t(COMMAND_KEYS[last.kind])
  const detail = last.detail ? ` (${last.detail})` : ''
  return [
    last.outcome === 'done'
      ? { kind: 'done', text: t('device.command.done', { command }) + detail }
      : { kind: 'failed', text: t('device.command.failed', { command }) + detail },
  ]
}
