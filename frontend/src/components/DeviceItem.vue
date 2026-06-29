<script setup lang="ts">
import type { DeviceInfo } from '@/types/device'
import { computed } from 'vue'
import DeviceDetail from './DeviceDetail.vue'

const props = defineProps<{
  device: DeviceInfo
  selected: boolean
}>()

const emit = defineEmits<{
  toggleSelect: [deviceId: string]
  setActive: [deviceId: string]
  disconnect: [deviceId: string]
  reconnect: [deviceId: string]
  cancelReconnect: [deviceId: string]
  remove: [deviceId: string]
}>()

const statusType = computed(() => {
  switch (props.device.status) {
    case 'online': return 'success'
    case 'offline': return 'danger'
    case 'reconnecting': return 'warning'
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
  <el-popover
    trigger="hover"
    placement="right-start"
    :width="260"
    :show-arrow="false"
    :offset="8"
    :show-after="200"
    popper-class="device-popover"
  >
    <template #reference>
      <div
        class="dev-item"
        :class="[`status-${device.status}`, { selected }]"
      >
        <el-checkbox
          :model-value="selected"
          size="small"
          @click.stop
          @change="emit('toggleSelect', device.id)"
        />
        <div class="dev-info">
          <span class="dev-name">{{ device.name }}</span>
          <span class="dev-ip">{{ device.ip }}:{{ device.port }}</span>
        </div>
        <div class="dev-meta">
          <span class="dev-status" :class="`text-${statusType}`">{{ statusText }}</span>
          <el-tag v-if="device.isActive" size="small" type="primary" effect="dark">活跃</el-tag>
        </div>
      </div>
    </template>
    <DeviceDetail
      :device="device"
      @set-active="emit('setActive', $event)"
      @disconnect="emit('disconnect', $event)"
      @reconnect="emit('reconnect', $event)"
      @cancel-reconnect="emit('cancelReconnect', $event)"
      @remove="emit('remove', $event)"
    />
  </el-popover>
</template>

<style scoped>
.dev-item {
  display: flex; align-items: center; gap: 6px;
  padding: 7px 8px; border-radius: var(--el-border-radius-base);
  font-size: var(--el-font-size-extra-small);
  border-left: 3px solid transparent; cursor: pointer;
  transition: background var(--el-transition-duration-fast);
}
.dev-item:hover { background: var(--el-fill-color-light); }

.dev-item.status-online  { background: var(--el-color-success-light-9); border-left-color: var(--el-color-success); }
.dev-item.status-offline { background: var(--el-color-danger-light-9);  border-left-color: var(--el-color-danger);  opacity: 0.65; }
.dev-item.status-offline:hover { opacity: 0.9; }
.dev-item.status-reconnecting { background: var(--el-color-warning-light-9); border-left-color: var(--el-color-warning); opacity: 0.85; }

.dev-item.selected { outline: 2px solid var(--el-color-primary); outline-offset: -1px; }

.dev-info { flex: 1; min-width: 0; }
.dev-name {
  color: var(--el-text-color-primary); font-weight: 500; display: block;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.dev-ip { font-size: 10px; color: var(--el-text-color-secondary); }
.dev-meta { text-align: right; flex-shrink: 0; display: flex; flex-direction: column; align-items: flex-end; gap: 2px; }
.dev-status { font-size: 10px; line-height: 1; }
.text-success { color: var(--el-color-success); }
.text-danger  { color: var(--el-color-danger); }
.text-warning { color: var(--el-color-warning); }
</style>

<style>
.device-popover {
  padding: 0 !important;
}
</style>
