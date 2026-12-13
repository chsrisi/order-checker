import { createApp, watch } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import { router } from './router'
import { useSession } from './stores/session'
import { useLive } from './stores/live'
import { useAccount } from './stores/account'
import { followPageTitle, loadAppEnv } from './lib/pageTitle'

const app = createApp(App)
app.use(createPinia())

const session = useSession()
const live = useLive()
const account = useAccount()
await session.restore()
void loadAppEnv()
followPageTitle(router)
// Live updates run while logged in; a logout anywhere (expired session, other tab) returns to login.
watch(
  () => session.status,
  (status) => {
    if (status === 'loggedIn') {
      live.start()
      void account.load()
    } else {
      live.stop()
      account.clear()
      if (status === 'loggedOut' && router.currentRoute.value.name !== 'login') void router.push({ name: 'login' })
    }
  },
  { immediate: true },
)

app.use(router)
app.mount('#app')
