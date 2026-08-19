<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { DeviceInfo } from '@/types/device'

const props = defineProps<{ device: DeviceInfo }>()

const statusClass = computed(() => {
  switch (props.device.status) {
    case 'online': return 'success'
    case 'reconnecting': return 'warning'
    default: return 'danger'
  }
})

const statusLabel = computed(() => {
  switch (props.device.status) {
    case 'online': return '在线'
    case 'reconnecting': return '重连中'
    default: return '离线'
  }
})

const emit = defineEmits<{
  disconnect: [deviceId: string]
  reconnect: [deviceId: string]
  cancelReconnect: [deviceId: string]
  remove: [deviceId: string]
}>()

const UPLOAD_TARGET_DIR_KEY = 'upload-target-dir'

const uploading = ref(false)

async function handleUploadFiles() {
  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('传输功能需要 pywebview 环境')
    return
  }
  let remembered: { key: string; value: string | null } | null = null
  try {
    remembered = await api.get_remembered_path(UPLOAD_TARGET_DIR_KEY)
  } catch { /* 读取失败用默认目录 */ }
  let targetDir = ''
  try {
    const { value } = await ElMessageBox.prompt(
      '输入设备端目标目录（绝对路径）：',
      '传输文件到设备',
      {
        inputValue: remembered?.value || '/sdcard/Download',
        confirmButtonText: '选择文件…',
        cancelButtonText: '取消',
      }
    )
    targetDir = value
  } catch {
    return // 用户取消
  }
  if (!targetDir.startsWith('/')) {
    ElMessage.warning('目录必须是绝对路径（以 / 开头）')
    return
  }
  try {
    await api.set_remembered_path(UPLOAD_TARGET_DIR_KEY, targetDir)
  } catch { /* 记忆失败不阻塞上传 */ }
  uploading.value = true
  try {
    const res = await api.upload_files(props.device.id, targetDir)
    if (res.cancelled) return
    if (res.reason) {
      ElMessage.error(res.reason)
      return
    }
    const results = res.results || []
    const ok = results.filter(r => !r.error)
    const fail = results.filter(r => r.error)
    if (fail.length === 0) {
      ElMessage.success(`已传输 ${ok.length} 个文件到设备`)
    } else {
      ElMessage.warning(`成功 ${ok.length} 个，失败 ${fail.length} 个`)
      for (const r of fail) ElMessage.error(`${r.name}: ${r.error}`)
    }
  } catch (e) {
    ElMessage.error('传输失败: ' + String(e))
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div class="detail-card">
    <div class="detail-header">
      <span class="detail-name">{{ device.name }}</span>
      <span class="detail-status" :class="`text-${statusClass}`">{{ statusLabel }}</span>
    </div>
    <div class="detail-body">
      <div class="detail-row">
        <span class="detail-label">IP</span>
        <span class="detail-value">{{ device.ip }}:{{ device.port }}</span>
      </div>
      <div v-if="device.status === 'online'" class="detail-row">
        <span class="detail-label">延迟</span>
        <span class="detail-value text-success">{{ device.latency }}ms</span>
      </div>
      <div v-if="device.status === 'reconnecting'" class="detail-row">
        <span class="detail-label">重连</span>
        <span class="detail-value text-warning">{{ device.reconnectRetry }}/{{ device.reconnectMax }}</span>
      </div>
      <div v-if="device.resolution" class="detail-row">
        <span class="detail-label">分辨率</span>
        <span class="detail-value">{{ device.resolution }}</span>
      </div>
      <div v-if="device.autojsVersion" class="detail-row">
        <span class="detail-label">AutoJS</span>
        <span class="detail-value">v{{ device.autojsVersion }}</span>
      </div>
    </div>
    <div class="detail-actions">
      <el-button
        v-if="device.status === 'online'"
        size="small" :loading="uploading" @click="handleUploadFiles"
      >传输文件</el-button>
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
  padding: 12px 16px;
}
.detail-header {
  display: flex; justify-content: space-between; align-items: center;
  margin-bottom: 8px;
}
.detail-name {
  color: var(--el-text-color-primary); font-weight: 600;
  font-size: var(--el-font-size-medium);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 140px;
}
.detail-status {
  font-size: var(--el-font-size-extra-small); flex-shrink: 0;
}
.detail-body {
  display: flex; flex-direction: column; gap: 4px;
  padding: 8px 0; border-top: 1px solid var(--el-border-color-lighter);
  border-bottom: 1px solid var(--el-border-color-lighter);
  margin-bottom: 8px;
}
.detail-row {
  display: flex; justify-content: space-between; align-items: center;
  font-size: var(--el-font-size-extra-small); line-height: 1.6;
}
.detail-label {
  color: var(--el-text-color-secondary); flex-shrink: 0;
}
.detail-value {
  color: var(--el-text-color-regular); text-align: right;
}
.detail-actions {
  display: flex; gap: 6px; flex-wrap: wrap;
}
.text-success { color: var(--el-color-success); }
.text-warning { color: var(--el-color-warning); }
.text-danger  { color: var(--el-color-danger); }
</style>
