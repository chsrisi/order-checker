import { describe, expect, it } from 'vitest'
import type { Schemas } from '../api'
import { actionsFor, formatLeft, pickerRows, presence, switchState, switchSummary, updateTokenText, configBody, configForm, commandStates, scanInputLabel } from './devices'

type Device = Schemas['AdminDeviceResponse']
const NOW = new Date(Date.UTC(2026, 10, 27, 10, 0, 0))
const iso = (secondsFromNow: number) => new Date(NOW.getTime() + secondsFromNow * 1000).toISOString()

const device = (over: Partial<Device> = {}): Device => ({
  id: 'dev1aaaaaaaa',
  status: 'active',
  label: 'MT67-2',
  model: 'Newland MT67',
  current_username: 'dina',
  enrolled_at: iso(-3600),
  online: true,
  reachable: false,
  has_update_token: false,
  assignment: null,
  last_assignment: null,
  ...over,
})
const waiting = (admin = 'boss') => ({ username: 'eko', mode: 'direct' as const, admin, created_at: iso(-19), expires_at: iso(581) })
const last = (outcome: 'collected' | 'expired' | 'replaced' | 'cancelled' | 'invalid', ago: number, mode: 'direct' | 'preselect' = 'direct') => ({
  username: 'eko',
  mode,
  admin: 'boss',
  outcome,
  at: iso(-ago),
})

describe('device status line (P-27)', () => {
  it('tells online, logged out but reachable, and offline apart', () => {
    expect(presence(device()).text).toBe('● Online · dina')
    expect(presence(device({ online: false, reachable: true })).text).toBe('◐ Logged out, reachable')
    expect(presence(device({ online: false })).text).toBe('○ Offline')
  })
})

describe('actions per status (V2_UX §2.8)', () => {
  const keys = (d: Device) => ({ primary: actionsFor(d).primary, menu: actionsFor(d).menu.map((m) => m.key) })

  it('pending: approve first; switch, rename, revoke in the menu', () => {
    expect(keys(device({ status: 'pending' }))).toEqual({ primary: 'approve', menu: ['switch', 'rename', 'settings', 'updateNow', 'revoke'] })
  })

  it('active: switch first; log out, rename, revoke in the menu', () => {
    expect(keys(device())).toEqual({ primary: 'switch', menu: ['logout', 'rename', 'settings', 'updateNow', 'reloadConfig', 'revoke'] })
  })

  it('a waiting switch puts Cancel first and keeps Switch to replace it', () => {
    expect(keys(device({ assignment: waiting() }))).toEqual({ primary: 'cancel', menu: ['switch', 'logout', 'rename', 'settings', 'updateNow', 'reloadConfig', 'revoke'] })
  })

  it('revoked: nothing', () => {
    expect(keys(device({ status: 'revoked' }))).toEqual({ primary: null, menu: [] })
  })
})

describe('switch state', () => {
  it('counts down while waiting, naming another admin', () => {
    expect(formatLeft(581)).toBe('9:41')
    expect(formatLeft(-3)).toBe('0:00')
    const mine = switchState(device({ assignment: waiting() }), NOW, 'boss')
    expect(mine).toMatchObject({ kind: 'waiting', text: '⟳ Switching to eko · waiting for the scanner · 9:41 left' })
    expect(switchState(device({ assignment: waiting('ana') }), NOW, 'boss')?.text).toBe(
      '⟳ ana is switching to eko · waiting for the scanner · 9:41 left',
    )
  })

  it('shows a collected switch for a minute', () => {
    expect(switchState(device({ last_assignment: last('collected', 30) }), NOW)?.text).toBe('✓ eko logged in by boss')
    expect(switchState(device({ last_assignment: last('collected', 30, 'preselect') }), NOW)?.text).toBe('✓ eko selected on the scanner')
    expect(switchState(device({ last_assignment: last('collected', 61) }), NOW)).toBeNull()
  })

  it('warns about an expired or dropped switch for ten minutes', () => {
    expect(switchState(device({ last_assignment: last('expired', 60) }), NOW)).toMatchObject({ kind: 'expired' })
    expect(switchState(device({ last_assignment: last('invalid', 60) }), NOW)).toMatchObject({ kind: 'invalid' })
    expect(switchState(device({ last_assignment: last('expired', 601) }), NOW)).toBeNull()
  })

  it('shows nothing for a cancelled or replaced one', () => {
    expect(switchState(device({ last_assignment: last('cancelled', 5) }), NOW)).toBeNull()
    expect(switchState(device({ last_assignment: last('replaced', 5) }), NOW)).toBeNull()
  })
})

describe('switch dialog', () => {
  // The server lists workers only (`/admin/users`, `users_update`); no role filter here (T11.2).
  const workers = ['eko', 'ana', 'dina'].map((username) => ({ username, scope: 'client', language: 'id' as const }))
  const other = device({ id: 'dev2bbbbbbbb', label: 'MT67-1', current_username: 'eko' })

  it('lists client workers by name, marked here and elsewhere, filtered by the search', () => {
    expect(pickerRows(workers, [device(), other], device(), '')).toEqual([
      { username: 'ana', here: false, elsewhere: [] },
      { username: 'dina', here: true, elsewhere: [] },
      { username: 'eko', here: false, elsewhere: ['MT67-1'] },
    ])
    expect(pickerRows(workers, [device(), other], device(), ' EK').map((r) => r.username)).toEqual(['eko'])
  })

  it('says exactly what happens', () => {
    expect(switchSummary(device(), null, 'direct')).toBe('Choose a worker.')
    expect(switchSummary(device(), 'eko', 'direct')).toBe('dina is logged out on MT67-2; eko is logged in without a password.')
    expect(switchSummary(device({ online: false, reachable: true }), 'eko', 'preselect')).toBe('eko is selected on its login screen.')
    expect(switchSummary(device({ online: false }), 'eko', 'direct')).toBe(
      'eko is logged in without a password. MT67-2 is offline: it switches when it checks in within 10 min.',
    )
  })
})

describe('updateTokenText (T8.2, P-72)', () => {
  it('says whether the device holds an update token', () => {
    expect(updateTokenText(device({ has_update_token: true }))).toBe('Update token: yes')
    expect(updateTokenText(device({ has_update_token: false }))).toBe('Update token: no')
    expect(updateTokenText(device({ status: 'pending' }))).toBe('Update token: no')
  })
  it('says nothing for a revoked device', () => {
    expect(updateTokenText(device({ status: 'revoked', has_update_token: false }))).toBeNull()
  })
})

describe('device settings form (T8.5, P-73)', () => {
  const empty = { primary: '', fallback: '', scanInput: 'default' as const, scanSuffix: 'default' as const, map: 'default' as const }

  it('reads nothing pushed as defaults', () => {
    expect(configForm(device())).toEqual(empty)
  })
  it('reads what is pushed', () => {
    const d = device({ config: { server_profile: { primary: 'https://api.example.com', fallback: null }, scan_suffix: 'tab' } })
    expect(configForm(d)).toEqual({ ...empty, primary: 'https://api.example.com', scanSuffix: 'tab' })
  })
  it('reads and writes the map switch, off included', () => {
    expect(configForm(device({ config: { warehouse_map: false } }))).toEqual({ ...empty, map: 'off' })
    expect(configForm(device({ config: { warehouse_map: true } }))).toEqual({ ...empty, map: 'on' })
    expect(configBody({ ...empty, map: 'off' })).toEqual({ body: { warehouse_map: false } })
    expect(configBody({ ...empty, map: 'on' })).toEqual({ body: { warehouse_map: true } })
  })
  it('leaves defaults and empty fields out of the body', () => {
    expect(configBody(empty)).toEqual({ body: {} })
    expect(configBody({ ...empty, primary: ' https://api.example.com ', scanInput: 'wedge', scanSuffix: 'enter' })).toEqual({
      body: { server_profile: { primary: 'https://api.example.com', fallback: null }, scan_input: 'wedge', scan_suffix: 'enter' },
    })
    expect(configBody({ ...empty, primary: 'https://a.example.com', fallback: 'http://192.168.1.50:8000' })).toEqual({
      body: { server_profile: { primary: 'https://a.example.com', fallback: 'http://192.168.1.50:8000' } },
    })
  })
  it('reads and writes camera input (step 23)', () => {
    expect(configForm(device({ config: { scan_input: 'camera' } }))).toEqual({ ...empty, scanInput: 'camera' })
    expect(configBody({ ...empty, scanInput: 'camera' })).toEqual({ body: { scan_input: 'camera' } })
  })
  it('labels the pushed scan input for the list, nothing when the device decides', () => {
    expect(scanInputLabel(device({ config: { scan_input: 'camera' } }))).toBe('Camera')
    expect(scanInputLabel(device({ config: { scan_input: 'wedge' } }))).toBe('Scanner (keyboard)')
    expect(scanInputLabel(device())).toBeNull()
    expect(scanInputLabel(device({ config: { scan_suffix: 'tab' } }))).toBeNull()
  })
  it('refuses a fallback alone and addresses that are not http(s) hosts', () => {
    expect(configBody({ ...empty, fallback: 'http://192.168.1.50:8000' })).toEqual({ error: 'device.settings.needPrimary' })
    expect(configBody({ ...empty, primary: 'ftp://x' })).toEqual({ error: 'device.settings.badAddress' })
    expect(configBody({ ...empty, primary: 'https://a.example.com/path' })).toEqual({ error: 'device.settings.badAddress' })
  })
})

describe('commandStates (T8.4b)', () => {
  const cmd = (kind: 'update_now' | 'refresh_config') => ({ id: 'c1', kind, admin: 'boss', created_at: iso(-5), expires_at: iso(86_000) })
  const last = (outcome: 'done' | 'failed' | 'cancelled', ago: number, detail: string | null = null) => ({
    id: 'c1',
    kind: 'update_now' as const,
    admin: 'boss',
    outcome,
    detail,
    at: iso(-ago),
  })

  it('lists waiting commands', () => {
    expect(commandStates(device({ commands: [cmd('update_now'), cmd('refresh_config')] }), NOW)).toEqual([
      { kind: 'waiting', text: 'Update now: waiting for the device' },
      { kind: 'waiting', text: 'Reload settings: waiting for the device' },
    ])
  })
  it('shows how the last one ended for a while, with the device detail', () => {
    expect(commandStates(device({ last_command: last('done', 10, 'up_to_date') }), NOW)).toEqual([
      { kind: 'done', text: 'Update now: done (up_to_date)' },
    ])
    expect(commandStates(device({ last_command: last('done', 120) }), NOW)).toEqual([])
    expect(commandStates(device({ last_command: last('failed', 120, 'profile_unreachable') }), NOW)).toEqual([
      { kind: 'failed', text: 'Update now: failed (profile_unreachable)' },
    ])
    expect(commandStates(device({ last_command: last('failed', 11 * 60) }), NOW)).toEqual([])
  })
  it('does not show a cancel, and a waiting command hides the last outcome', () => {
    expect(commandStates(device({ last_command: last('cancelled', 5) }), NOW)).toEqual([])
    expect(commandStates(device({ commands: [cmd('update_now')], last_command: last('done', 5) }), NOW)).toHaveLength(1)
  })
})
