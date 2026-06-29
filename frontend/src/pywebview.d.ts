/** pywebview JS API 类型声明 */

export {}

declare global {
  interface Window {
    pywebview?: {
      api: {
        add_device: (name: string, ip: string, port: number) => Promise<Record<string, unknown>>
        remove_device: (device_id: string) => Promise<void>
        list_devices: () => Promise<Record<string, unknown>[]>
        get_device: (device_id: string) => Promise<Record<string, unknown> | null>
        connect_device: (device_id: string) => Promise<Record<string, unknown>>
        disconnect_device: (device_id: string) => Promise<Record<string, unknown>>
      }
    }
  }
}
