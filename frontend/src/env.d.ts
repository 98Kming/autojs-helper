/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<object, object, unknown>
  export default component
}

declare global {
  interface PywebviewAPI {
    add_device: (name: string, ip: string, port: number) => Promise<Record<string, unknown>>
    remove_device: (device_id: string) => Promise<void>
    list_devices: () => Promise<Record<string, unknown>[]>
    get_device: (device_id: string) => Promise<Record<string, unknown> | null>
    set_active: (device_id: string) => Promise<void>
    get_active_device: () => Promise<Record<string, unknown> | null>
  }

  interface Window {
    pywebview: { api: PywebviewAPI }
  }
}
