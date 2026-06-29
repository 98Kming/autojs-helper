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
    <div class="detail-fields">
      <div>IP：{{ device.ip }}:{{ device.port }}</div>
      <div v-if="device.status === 'online'">
        延迟：<span style="color:#4caf50">{{ device.latency }}ms</span>
      </div>
      <div v-if="device.status === 'reconnecting'">
        状态：<span style="color:#ff9800">重连中 ({{ device.reconnectRetry }}/{{ device.reconnectMax }})</span>
      </div>
      <div v-if="device.resolution">分辨率：{{ device.resolution }}</div>
      <div v-if="device.autojsVersion">AutoJS：v{{ device.autojsVersion }}</div>
      <div>在线时长：{{ formatDuration(device.onlineDuration) }}</div>
    </div>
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
.detail-card {
  background: #232340; border: 1px solid #4fc3f7;
  border-radius: 6px; padding: 12px 14px;
  font-size: 12px; color: #ccc;
  box-shadow: 0 4px 20px rgba(0,0,0,0.4); min-width: 200px;
  pointer-events: auto;
}
.detail-title { color: #4fc3f7; font-size: 10px; margin-bottom: 6px; }
.detail-name { color: #fff; font-weight: 600; font-size: 13px; margin-bottom: 4px; }
.detail-fields { display: flex; flex-direction: column; gap: 2px; font-size: 11px; color: #aaa; }
.detail-actions { display: flex; gap: 4px; margin-top: 8px; flex-wrap: wrap; }
</style>
