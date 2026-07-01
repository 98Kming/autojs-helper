import { ref, computed } from 'vue'
import type { DeviceInfo, DeviceForm, DeviceStatus } from '@/types/device'

function generateId(): string {
  return `dev_${crypto.randomUUID().slice(0, 12)}`
}

function isPywebviewAvailable(): boolean {
  return typeof window !== 'undefined' && window.pywebview?.api !== undefined
}

/** 并发限制执行器 */
async function withConcurrencyLimit<T>(
  items: T[],
  fn: (item: T) => Promise<void>,
  limit: number,
): Promise<void> {
  const queue = [...items]
  async function worker() {
    while (queue.length > 0) {
      const item = queue.shift()
      if (item) await fn(item)
    }
  }
  await Promise.allSettled(Array.from({ length: Math.min(limit, items.length) }, () => worker()))
}

const STORAGE_KEY = 'autojs-helper:selected-device-ids'

/** 从 localStorage 恢复勾选状态 */
function loadPersistedSelectedIds(): Set<string> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return new Set()
    const parsed: unknown = JSON.parse(raw)
    if (!Array.isArray(parsed)) return new Set()
    const ids: string[] = parsed.filter((id): id is string => typeof id === 'string')
    return new Set(ids)
  } catch {
    return new Set()
  }
}

/** 持久化勾选状态到 localStorage */
function persistSelectedIds(ids: Set<string>) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...ids]))
  } catch { /* localStorage 不可用时忽略 */ }
}

/** 共享状态（模块级单例），确保多个组件调用 useDevices 读到同一份数据 */
const _sharedDevices = ref<DeviceInfo[]>([])
const _sharedSelectedIds = ref<Set<string>>(loadPersistedSelectedIds())

export function useDevices() {
  const devices = _sharedDevices
  const selectedIds = _sharedSelectedIds
  let _pollTimer: ReturnType<typeof setInterval> | null = null

  const onlineCount = computed(() =>
    devices.value.filter(d => d.status === 'online').length
  )
  const hasSelection = computed(() => selectedIds.value.size > 0)

  function addDevice(form: DeviceForm): DeviceInfo {
    const device: DeviceInfo = {
      id: generateId(),
      name: form.name,
      ip: form.ip,
      port: form.port,
      status: 'offline',
      latency: null,
      resolution: null,
      autojsVersion: null,
      onlineDuration: null,
      reconnectRetry: 0,
      reconnectMax: 10,
      autoReconnect: true,
    }
    devices.value.push(device)
    return device
  }

  async function syncAddDevice(form: DeviceForm): Promise<string | undefined> {
    const api = window.pywebview?.api
    if (api) {
      try {
        const remote = await api.add_device(form.name, form.ip, form.port) as Record<string, unknown>
        const deviceId = remote.id as string
        const device: DeviceInfo = {
          id: deviceId,
          name: form.name,
          ip: form.ip,
          port: form.port,
          status: 'offline',
          latency: null,
          resolution: null,
          autojsVersion: null,
          onlineDuration: null,
          reconnectRetry: 0,
          reconnectMax: 10,
          autoReconnect: true,
        }
        devices.value.push(device)
        return deviceId
      } catch {
        // 后端添加失败，降级为本地添加
        addDevice(form)
        return undefined
      }
    }
    addDevice(form)
    return undefined
  }

  function updateStatus(deviceId: string, status: DeviceStatus) {
    const d = devices.value.find(d => d.id === deviceId)
    if (d) d.status = status
  }

  function updateDevice(deviceId: string, patch: Partial<DeviceInfo>) {
    const d = devices.value.find(d => d.id === deviceId)
    if (d) Object.assign(d, patch)
  }

  async function removeDevice(deviceId: string) {
    // 先调后端删除确保持久化，无论结果如何都在前端移除
    try {
      const api = window.pywebview?.api
      if (api) await api.remove_device(deviceId)
    } catch (e) {
      console.warn('[removeDevice] 后端删除失败，设备重启后可能重新出现:', e)
    }
    devices.value = devices.value.filter(d => d.id !== deviceId)
  }

  // ---- 勾选 ----
  function toggleSelect(deviceId: string) {
    const s = new Set(selectedIds.value)
    s.has(deviceId) ? s.delete(deviceId) : s.add(deviceId)
    selectedIds.value = s
    persistSelectedIds(s)
  }
  function selectAll() {
    const s = new Set(devices.value.map(d => d.id))
    selectedIds.value = s
    persistSelectedIds(s)
  }
  function clearSelection() {
    const s = new Set<string>()
    selectedIds.value = s
    persistSelectedIds(s)
  }

  // ---- 连接/断开 ----
  async function connectDevice(deviceId: string) {
    updateStatus(deviceId, 'reconnecting')
    try {
      const api = window.pywebview?.api
      if (api) {
        const result = await api.connect_device(deviceId)
        updateDevice(deviceId, {
          status: 'online',
          latency: result.latency as number ?? null,
          resolution: result.resolution as string ?? null,
          autojsVersion: result.autojsVersion as string ?? null,
          onlineDuration: result.onlineDuration as number ?? null,
          reconnectRetry: (result.reconnectRetry as number) ?? 0,
        })
      } else {
        // 浏览器开发模式降级 mock
        updateDevice(deviceId, { status: 'online', latency: 12, reconnectRetry: 0 })
      }
    } catch {
      updateStatus(deviceId, 'offline')
    }
  }

  async function disconnectDevice(deviceId: string) {
    try {
      const api = window.pywebview?.api
      if (api) {
        await api.disconnect_device(deviceId)
      }
    } finally {
      updateDevice(deviceId, {
        status: 'offline',
        latency: null,
        onlineDuration: null,
      })
    }
  }

  // ---- 批量操作 ----
  async function batchConnect() {
    const targets = devices.value.filter(
      d => selectedIds.value.has(d.id) && d.status !== 'online'
    )
    await withConcurrencyLimit(targets, d => connectDevice(d.id), 5)
    clearSelection()
  }

  async function batchDisconnect() {
    const targets = devices.value.filter(
      d => selectedIds.value.has(d.id) && d.status === 'online'
    )
    await withConcurrencyLimit(targets, d => disconnectDevice(d.id), 5)
    clearSelection()
  }

  async function batchRemove() {
    await Promise.allSettled(Array.from(selectedIds.value).map(id => removeDevice(id)))
    clearSelection()
  }

  // ---- 初始加载 ----

  async function loadDevices() {
    if (!isPywebviewAvailable()) return
    const api = window.pywebview!.api!
    try {
      const list = await api.list_devices() as Record<string, unknown>[]
      devices.value = list.map(remote => ({
        id: remote.id as string,
        name: remote.name as string,
        ip: remote.ip as string,
        port: remote.port as number,
        status: (remote.status as DeviceStatus) || 'offline',
        latency: (remote.latency as number) ?? null,
        resolution: (remote.resolution as string) ?? null,
        autojsVersion: (remote.autojsVersion as string) ?? null,
        onlineDuration: (remote.onlineDuration as number) ?? null,
        reconnectRetry: (remote.reconnectRetry as number) ?? 0,
        reconnectMax: (remote.reconnectMax as number) ?? 10,
        autoReconnect: (remote.autoReconnect as boolean) ?? true,
      }))
    } catch (e) {
      console.error('[loadDevices] error:', e)
    }
    // 清理已不存在的勾选 ID
    const validIds = new Set(devices.value.map(d => d.id))
    const currentSelected = selectedIds.value
    if ([...currentSelected].some(id => !validIds.has(id))) {
      const cleaned = new Set([...currentSelected].filter(id => validIds.has(id)))
      selectedIds.value = cleaned
      persistSelectedIds(cleaned)
    }
  }

  // ---- 状态轮询 ----
  function startPolling(intervalMs = 3000) {
    stopPolling()
    if (!isPywebviewAvailable()) return
    _pollTimer = setInterval(async () => {
      try {
        const api = window.pywebview?.api
        if (!api) return
        const list = await api.list_devices()
        for (const remote of list) {
          const local = devices.value.find(d => d.id === remote.id)
          if (local &&
            (local.status !== remote.status ||
             local.latency !== remote.latency ||
             local.reconnectRetry !== remote.reconnectRetry)) {
            updateDevice(remote.id as string, {
              status: remote.status as DeviceStatus,
              latency: remote.latency as number ?? null,
              resolution: remote.resolution as string ?? null,
              autojsVersion: remote.autojsVersion as string ?? null,
              onlineDuration: remote.onlineDuration as number ?? null,
              reconnectRetry: remote.reconnectRetry as number,
            })
          }
        }
      } catch { /* pywebview 不可用时忽略 */ }
    }, intervalMs)
  }

  function stopPolling() {
    if (_pollTimer) {
      clearInterval(_pollTimer)
      _pollTimer = null
    }
  }

  return {
    devices, selectedIds,
    onlineCount, hasSelection,
    addDevice, syncAddDevice, updateStatus, removeDevice, updateDevice,
    connectDevice, disconnectDevice, loadDevices,
    toggleSelect, selectAll, clearSelection,
    batchConnect, batchDisconnect, batchRemove,
    startPolling, stopPolling,
  }
}
