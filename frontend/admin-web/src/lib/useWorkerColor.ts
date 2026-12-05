import { useTheme } from './theme'
import { workerColor } from './workerColor'
import { useWorkerColors } from '../stores/workerColors'

/** `color(username)` for the current theme (T15.1). Call inside a component. */
export function useWorkerColor() {
  const colors = useWorkerColors()
  colors.ensure()
  const { resolved } = useTheme()
  return (username: string | null | undefined) => workerColor(username, colors.assigned, resolved.value)
}
