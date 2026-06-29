<script setup lang="ts">
import type { DeviceInfo } from '@/types/device'
import { computed } from 'vue'

const props = defineProps<{
  device: DeviceInfo
  selected: boolean
}>()

const emit = defineEmits<{
  toggleSelect: [deviceId: string]
}>()

const statusColor = computed(() => {
  switch (props.device.status) {
    case 'online': return '#4caf50'
    case 'offline': return '#f44336'
    case 'reconnecting': return '#ff9800'
  }
})

const statusText = computed(() => {
  switch (props.device.status) {
    case 'online': return `● ${props.device.latency ?? '--'}ms`
    case 'offline': return '●'
    case 'reconnecting': return `⟳ ${props.device.reconnectRetry}/${props.device.reconnectMax}`
  }
})
</script>

<template>
  <div
    class="dev-item"
    :class="[device.status, { selected }]"
  >
    <el-checkbox
      :model-value="selected"
      size="small"
      @change="emit('toggleSelect', device.id)"
    />
    <div class="dev-info">
      <span class="dev-name">{{ device.name }}</span>
      <span class="dev-ip">{{ device.ip }}:{{ device.port }}</span>
    </div>
    <div class="dev-meta">
      <span class="dev-status" :style="{ color: statusColor }">{{ statusText }}</span>
      <span v-if="device.isActive" class="active-badge">活跃</span>
    </div>
  </div>
</template>

<style scoped>
.dev-item {
  display: flex; align-items: center; gap: 6px;
  padding: 7px 8px; border-radius: 4px; font-size: 12px;
  border-left: 3px solid transparent; transition: background 0.15s;
}
.dev-item:hover { background: #253548; }
.dev-item.online { background: #1e2a3a; border-left-color: #4caf50; }
.dev-item.offline { background: #1f1a1a; border-left-color: #f44336; opacity: 0.6; }
.dev-item.reconnecting { background: #1f1e1a; border-left-color: #ff9800; opacity: 0.85; }
.dev-item.selected { outline: 1px solid #4fc3f7; }
.dev-info { flex: 1; min-width: 0; }
.dev-name { color: #e0e0e0; font-weight: 500; display: block;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dev-ip { font-size: 9px; color: #777; }
.dev-meta { text-align: right; flex-shrink: 0; }
.dev-status { font-size: 9px; }
.active-badge { font-size: 7px; color: #4fc3f7; background: #1a3040;
  padding: 1px 4px; border-radius: 2px; display: inline-block; margin-left: 3px; }
</style>
