import { ref } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import { useDevices, type Device } from '../stores/devices'
import { useWorkers } from '../stores/workers'
import { deviceName, type DeviceAction, type DeviceConfigBody, type SwitchMode } from './devices'
import { t } from '../i18n'
import { errorText } from './errors'

/**
 * Runs a device action from a card or a table row (T8.6, V2_UX §2.8). Approve and Log out act at
 * once, Revoke asks first (P-26); Switch and Rename open the dialogs the view renders.
 */
export function useDeviceActions() {
  const devices = useDevices()
  const workers = useWorkers()
  const dialog = useDialog()
  const message = useMessage()
  const switching = ref<Device | null>(null)
  const renaming = ref<Device | null>(null)
  const configuring = ref<Device | null>(null)

  async function attempt(fn: () => Promise<unknown>, done: string) {
    try {
      await fn()
      message.success(done)
    } catch (e) {
      message.error(errorText(e))
    }
  }

  function act(action: DeviceAction, d: Device) {
    const name = deviceName(d)
    switch (action) {
      case 'approve':
        return attempt(() => devices.approve(d.id), t('device.done.approved', { name }))
      case 'logout':
        return attempt(async () => {
          await devices.logout(d.id)
        }, d.current_username && d.online
          ? t('device.done.workerLoggedOut', { username: d.current_username, name })
          : t('device.done.loggedOut', { name }))
      case 'cancel':
        return attempt(() => devices.cancel(d.id), t('device.done.cancelled', { name }))
      case 'switch':
        void workers.load()
        switching.value = d
        return
      case 'rename':
        renaming.value = d
        return
      case 'settings':
        configuring.value = d
        return
      case 'updateNow':
        return attempt(() => devices.command(d.id, 'update_now'), t('device.done.commandSent', { name }))
      case 'reloadConfig':
        return attempt(() => devices.command(d.id, 'refresh_config'), t('device.done.commandSent', { name }))
      case 'revoke':
        dialog.error({
          title: t('device.revoke.title', { name }),
          content: t('device.revoke.content'),
          positiveText: t('device.revoke.confirm'),
          negativeText: t('common.cancel'),
          onPositiveClick: () => attempt(() => devices.revoke(d.id), t('device.done.revoked', { name })),
        })
    }
  }

  async function submitSwitch(username: string, mode: SwitchMode) {
    const d = switching.value!
    await devices.assign(d.id, username, mode)
    message.success(t('device.done.switching', { name: deviceName(d), username }))
  }

  async function submitRename(label: string) {
    const d = renaming.value!
    await devices.rename(d.id, label)
    message.success(label.trim() ? t('device.done.renamed', { label: label.trim() }) : t('device.done.nameCleared'))
  }

  async function submitConfig(body: DeviceConfigBody) {
    const d = configuring.value!
    await devices.setConfig(d.id, body)
    message.success(t('device.done.settingsSaved', { name: deviceName(d) }))
  }

  return { act, switching, renaming, configuring, submitSwitch, submitRename, submitConfig }
}
