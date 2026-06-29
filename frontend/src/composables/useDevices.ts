import { ref, computed } from 'vue'
import type { DeviceInfo, DeviceForm, DeviceStatus } from '@/types/device'

function generateId(): string {
  return `dev_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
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
      isActive: devices.value.length === 0,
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

  function setActive(deviceId: string) {
    devices.value.forEach(d => { d.isActive = (d.id === deviceId) })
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
    const wasActive = devices.value[idx].isActive
    devices.value.splice(idx, 1)
    if (wasActive && devices.value.length > 0) {
      devices.value[0].isActive = true
    }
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
    await Promise.allSettled(targets.map(d => connectDevice(d.id)))
    clearSelection()
  }

  async function batchDisconnect() {
    const targets = devices.value.filter(
      d => selectedIds.value.has(d.id) && d.status === 'online'
    )
    await Promise.allSettled(targets.map(d => disconnectDevice(d.id)))
    clearSelection()
  }

  function batchRemove() {
    Array.from(selectedIds.value).forEach(id => removeDevice(id))
    clearSelection()
  }

  return {
    devices, selectedIds,
    onlineCount, hasSelection,
    addDevice, setActive, updateStatus, removeDevice, updateDevice,
    connectDevice, disconnectDevice,
    toggleSelect, selectAll, clearSelection,
    batchConnect, batchDisconnect, batchRemove,
  }
}
