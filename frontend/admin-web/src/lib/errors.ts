import { ApiError } from '../api/http'
import { t, type Key } from '../i18n'
import { id } from '../i18n/id'
import { deviceStatusLabel } from './devices'
import { statusLabel } from './orders'
import { statusOptions, typeOptions } from './tasks'

/**
 * The console's words for a server error (T10.6, V2_LOCALIZATION_DELTA LQ4). Each code in
 * docs/API.md "Error codes" has an `error.<code>` entry; an unknown code, no code (an older
 * server) or a missing param falls back to the server's English `detail`, so a new server error
 * never shows nothing.
 */

const taskStatus = (s: string) => statusOptions().find((o) => o.value === s)?.label ?? s
const taskType = (s: string) => typeOptions().find((o) => o.value === s)?.label ?? s

/** Params that are values from a list the console already names (statuses, task types). */
const SHOWN: Record<string, Record<string, (value: string) => string>> = {
  order_picking_closed: { status: statusLabel },
  task_not_open: { status: taskStatus },
  task_close_blocked_only: { status: taskStatus },
  task_wrong_type: { type: taskType },
  device_status_conflict: { status: deviceStatusLabel },
}

const PLACEHOLDER = /\{(\w+)\}/g

/** The key for [code], if the console has words for it. */
export function errorKey(code: string): Key | null {
  const key = `error.${code}`
  return Object.hasOwn(id, key) ? (key as Key) : null
}

/** [code] in the current language, or null when unknown or a param it names is missing. */
export function codeText(code: string | null, params: Readonly<Record<string, string>> = {}): string | null {
  const key = code ? errorKey(code) : null
  if (!code || !key) return null
  const names = [...(id[key] as string).matchAll(PLACEHOLDER)].map((m) => m[1] as string)
  const filled: Record<string, string> = {}
  for (const name of names) {
    const value = params[name]
    if (value === undefined) return null
    filled[name] = SHOWN[code]?.[name]?.(value) ?? value
  }
  return t(key, filled)
}

/** What to show for anything a request threw. */
export function errorText(e: unknown): string {
  if (e instanceof ApiError) return codeText(e.code, e.params) ?? e.message
  return e instanceof Error ? e.message : String(e)
}
