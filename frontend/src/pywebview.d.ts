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

        // 图片管理
        list_images: () => Promise<{
          id: string; name: string; time: string; width: number; height: number; dataUrl: string
        }[]>
        delete_images: (ids: string[]) => Promise<{
          success: boolean; deleted: string[]; failed: { id: string; reason: string }[]
        }>
        download_images: (ids: string[]) => Promise<{
          success: boolean; cancelled: boolean; count?: number; reason?: string
        }>
        import_images: () => Promise<{
          success: boolean; imported?: string[]; failed?: { file: string; reason: string }[]; cancelled?: boolean
        }>
        save_image: (filename: string, dataBase64: string) => Promise<{
          success: boolean; id?: string; reason?: string
        }>
        get_image_data: (id: string) => Promise<{
          success: boolean; dataUrl?: string; reason?: string
        }>

        // 脚本管理
        script_list: () => Promise<{ name: string; mtime: number }[]>
        script_read: (name: string) => Promise<{ name: string; content: string }>
        script_save: (name: string, content: string) => Promise<{ name: string }>
        script_rename: (old_name: string, new_name: string) => Promise<{ name: string }>
        script_delete: (name: string) => Promise<{}>

        // 代码执行
        code_exec: (device_id: string, code: string) => Promise<{
          device_id: string; ip: string; result: string | null; error: string | null; elapsed_ms: number
        }>
        code_exec_multi: (device_ids: string[], code: string) => Promise<{
          device_id: string; ip: string; result: string | null; error: string | null; elapsed_ms: number
        }[]>

        // 截图
        screenshot_multi: (device_ids: string[]) => Promise<{
          device_id: string; success: boolean; filename?: string | null; error?: string | null
        }[]>

        // 勾选状态
        set_selected: (device_id: string, selected: boolean) => Promise<Record<string, unknown>>
      }
    }
  }
}
