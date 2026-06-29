<script setup lang="ts">
import type { DeviceInfo } from '@/types/device'

defineProps<{ device: DeviceInfo }>()

const emit = defineEmits<{
  setActive: [deviceId: string]
  disconnect: [deviceId: string]
  reconnect: [deviceId: string]
  cancelReconnect: [deviceId: string]
  remove: [deviceId: string]
}>()

function formatDuration(seconds: number | null): string {
  if (seconds === null) return '--'
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  return m > 0 ? `${m} 分钟` : `${s} 秒`
}
</script>

<template>
  <div class="detail-card">
    <div class="detail-title">📱 设备详情</div>
    <div class="detail-name">{{ device.name }}</div>
    <el-divider />
    <div class="detail-fields">
      <div>IP：{{ device.ip }}:{{ device.port }}</div>
      <div v-if="device.status === 'online'">
        延迟：<span class="text-success">{{ device.latency }}ms</span>
      </div>
      <div v-if="device.status === 'reconnecting'">
        状态：<span class="text-warning">重连中 ({{ device.reconnectRetry }}/{{ device.reconnectMax }})</span>
      </div>
      <div v-if="device.resolution">分辨率：{{ device.resolution }}</div>
      <div v-if="device.autojsVersion">AutoJS：v{{ device.autojsVersion }}</div>
      <div>在线时长：{{ formatDuration(device.onlineDuration) }}</div>
    </div>
    <el-divider />
    <div class="detail-actions">
      <el-button
        v-if="device.status === 'online' && !device.isActive"
        size="small" type="primary"
        @click="emit('setActive', device.id)"
      >设为活跃</el-button>
      <el-button
        v-if="device.status === 'online'"
        size="small" @click="emit('disconnect', device.id)"
      >断开</el-button>
      <el-button
        v-if="device.status === 'offline'"
        size="small" type="primary"
        @click="emit('reconnect', device.id)"
      >重连</el-button>
      <el-button
        v-if="device.status === 'reconnecting'"
        size="small" @click="emit('cancelReconnect', device.id)"
      >取消重连</el-button>
      <el-button size="small" @click="emit('remove', device.id)">移除</el-button>
    </div>
  </div>
</template>

<style scoped>
.detail-card { padding: 4px 0; }
.detail-title { color: var(--el-color-primary); font-size: var(--el-font-size-extra-small); margin-bottom: 8px; }
.detail-name {
  color: var(--el-text-color-primary); font-weight: 600;
  font-size: var(--el-font-size-large);
}
.detail-fields {
  display: flex; flex-direction: column; gap: 6px;
  font-size: var(--el-font-size-base); color: var(--el-text-color-regular);
}
.detail-actions { display: flex; gap: 6px; flex-wrap: wrap; }
.text-success { color: var(--el-color-success); }
.text-warning { color: var(--el-color-warning); }
</style>
