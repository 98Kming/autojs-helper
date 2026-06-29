import { ref, computed } from 'vue'
import type { DeviceInfo, DeviceForm, DeviceStatus } from '@/types/device'

function generateId(): string {
  return `dev_${crypto.randomUUID().slice(0, 12)}`
}

/** 并发限制执行器：最多同时执行 limit 个异步任务 */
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

export function useDevices() {
  const devices = ref<DeviceInfo[]>([])
  const selectedIds = ref<Set<string>>(new Set())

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

  function updateStatus(deviceId: string, status: DeviceStatus) {
    const d = devices.value.find(d => d.id === deviceId)
    if (d) d.status = status
  }

  function updateDevice(deviceId: string, patch: Partial<DeviceInfo>) {
    const d = devices.value.find(d => d.id === deviceId)
    if (d) Object.assign(d, patch)
  }

  function removeDevice(deviceId: string) {
    const idx = devices.value.findIndex(d => d.id === deviceId)
    if (idx === -1) return
    devices.value.splice(idx, 1)
  }

  // ---- 勾选 ----
  function toggleSelect(deviceId: string) {
    const s = new Set(selectedIds.value)
    s.has(deviceId) ? s.delete(deviceId) : s.add(deviceId)
    selectedIds.value = s
  }
  function selectAll() {
    selectedIds.value = new Set(devices.value.map(d => d.id))
  }
  function clearSelection() {
    selectedIds.value = new Set()
  }

  // ---- 单个连接/断开 ----
  async function connectDevice(deviceId: string) {
    updateStatus(deviceId, 'reconnecting')
    try {
      // TODO: 实际 WebSocket 连接逻辑后续实现（当前返回模拟数据）
      updateDevice(deviceId, {
        status: 'online',
        latency: 12,
        reconnectRetry: 0,
      })
    } catch {
      updateStatus(deviceId, 'offline')
    }
  }

  async function disconnectDevice(deviceId: string) {
    updateDevice(deviceId, {
      status: 'offline',
      latency: null,
      onlineDuration: null,
    })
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

  function batchRemove() {
    Array.from(selectedIds.value).forEach(id => removeDevice(id))
    clearSelection()
  }

  return {
    devices, selectedIds,
    onlineCount, hasSelection,
    addDevice, updateStatus, removeDevice, updateDevice,
    connectDevice, disconnectDevice,
    toggleSelect, selectAll, clearSelection,
    batchConnect, batchDisconnect, batchRemove,
  }
}
