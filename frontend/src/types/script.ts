/** 脚本信息 */
export interface ScriptInfo {
  name: string
  mtime: number | null
}

/** 执行输出条目 */
export interface ExecOutput {
  deviceId: string
  deviceName: string
  ip: string
  content: string
  isError: boolean
  elapsedMs: number
  timestamp: number
}

/** 控制台显示模式 */
export type ConsoleMode = 'merged' | 'split'
