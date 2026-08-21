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
        rename_image: (old_name: string, new_name: string) => Promise<{
          success: boolean; old_name?: string; new_name?: string; reason?: string
        }>

        // 脚本管理
        script_list: () => Promise<{ name: string; mtime: number }[]>
        script_read: (name: string) => Promise<{ name: string; content: string | null }>
        script_save: (name: string, content: string, overwrite?: boolean) => Promise<{ name: string }>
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

        // 图像处理
        crop_image: (img_id: string, x: number, y: number, w: number, h: number, filename?: string) => Promise<{
          success: boolean; filename?: string; id?: string; reason?: string
        }>
        grayscale_image: (img_id: string, filename?: string) => Promise<{
          success: boolean; filename?: string; id?: string; reason?: string
        }>
        threshold_image: (img_id: string, type: string, thresh: number, maxval: number, filename?: string) => Promise<{
          success: boolean; filename?: string; id?: string; reason?: string
        }>
        adaptive_threshold: (img_id: string, method: string, type: string, maxval: number, block: number, c: number, filename?: string) => Promise<{
          success: boolean; filename?: string; id?: string; reason?: string
        }>
        in_range_image: (img_id: string, lower: string, upper: string, filename?: string) => Promise<{
          success: boolean; filename?: string; id?: string; reason?: string
        }>
        interval_image: (img_id: string, color: string, interval: number, filename?: string) => Promise<{
          success: boolean; filename?: string; id?: string; reason?: string
        }>
        find_image_on_device: (device_id: string, img_id: string, threshold?: number, region?: { x: number; y: number; w: number; h: number } | null, scale?: number, scaleTarget?: "template" | "screen") => Promise<{
          device_id: string; success: boolean; matches?: { x: number; y: number; similarity: number }[]; matchCount?: number; error?: string | null
        }>
        ocr_on_device: (device_id: string, region?: { x: number; y: number; w: number; h: number } | null, image_base64?: string | null) => Promise<{
          device_id: string; success: boolean; texts: { text: string; confidence: number | null; bounds: { left: number; top: number; right: number; bottom: number } | null }[]; image_base64: string | null; image_width: number | null; image_height: number | null; error: string | null
        }>

        // 发送到设备
        send_image_to_device: (device_id: string, img_id: string, target_dir: string, overwrite?: boolean) => Promise<{
          device_id: string; success: boolean; path?: string | null; error?: string | null
        }>

        // 文件传输（PC→设备）
        upload_files: (device_id: string, target_dir: string, overwrite?: boolean) => Promise<{
          success: boolean; cancelled: boolean; reason?: string | null;
          results?: { name: string; size: number; path: string | null; error: string | null }[]
        }>

        // 勾选状态
        set_selected: (device_id: string, selected: boolean) => Promise<Record<string, unknown>>

        // 路径记忆
        get_remembered_path: (key: string) => Promise<{ key: string; value: string | null }>
        set_remembered_path: (key: string, path: string) => Promise<{ success: boolean }>
      }
    }
  }
}
