/** 设备连接状态 */
export type DeviceStatus = 'online' | 'offline' | 'reconnecting'

/** 设备信息 */
export interface DeviceInfo {
  id: string
  name: string
  ip: string
  port: number
  status: DeviceStatus
  isActive: boolean
  latency: number | null
  resolution: string | null
  autojsVersion: string | null
  onlineDuration: number | null
  reconnectRetry: number
  reconnectMax: number
  autoReconnect: boolean
}

/** 新建设备表单 */
export interface DeviceForm {
  name: string
  ip: string
  port: number
}
