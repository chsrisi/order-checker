/// <reference types="vite/client" />
/** package.json's version, set by vite.config.ts at build time. */
declare const __CONSOLE_VERSION__: string
declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<object, object, unknown>
  export default component
}
