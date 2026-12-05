import type { Schemas } from '../api'
import { t } from '../i18n'

type Device = Schemas['AdminDeviceResponse']

/** The backend's username rule (`UserAuth`): letters, digits and `_`, at most 64. */
export function usernameProblem(value: string): string | null {
  const name = value.trim()
  if (!name) return t('worker.problem.enterUsername')
  if (name.length > 64) return t('worker.problem.max64')
  if (!/^[a-zA-Z0-9_]+$/.test(name)) return t('worker.problem.chars')
  return null
}

export function passwordProblem(password: string, confirm: string, minLength = 1): string | null {
  if (!password) return t('worker.problem.enterPassword')
  if (password.length < minLength) return t('worker.problem.minLength', { n: minLength })
  if (password.length > 256) return t('worker.problem.max256')
  if (password !== confirm) return t('worker.problem.mismatch')
  return null
}

/** Devices a worker is logged in on now (`current_username`), online ones first. */
export function devicesOf(username: string, devices: Device[]): Device[] {
  return devices
    .filter((d) => d.current_username === username && d.status !== 'revoked')
    .sort((a, b) => Number(b.online) - Number(a.online))
}

export function deviceName(d: Device): string {
  return d.label || d.model || d.id.slice(0, 8)
}
