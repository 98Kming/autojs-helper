<script setup lang="ts">
import { computed, h, ref } from 'vue'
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
const UPLOAD_OVERWRITE_KEY = 'file-upload-overwrite'

const uploading = ref(false)
// 弹窗内受控状态（VNode 绑定，Element Plus MessageBox 的自定义 message 无法用 v-model）
const dirInput = ref('')
const overwriteInput = ref(false)

async function handleUploadFiles() {
  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('传输功能需要 pywebview 环境')
    return
  }
  try {
    const [dir, overwrite] = await Promise.all([
      api.get_remembered_path(UPLOAD_TARGET_DIR_KEY),
      api.get_remembered_path(UPLOAD_OVERWRITE_KEY),
    ])
    dirInput.value = dir?.value || '/sdcard/Download'
    overwriteInput.value = overwrite?.value === '1'
  } catch {
    // 读取失败用默认目录与默认不覆盖
    dirInput.value = '/sdcard/Download'
    overwriteInput.value = false
  }
  try {
    await ElMessageBox.confirm(
      h('div', { class: 'transfer-dialog' }, [
        h('input', {
          value: dirInput.value,
          onInput: (e: Event) => { dirInput.value = (e.target as HTMLInputElement).value },
        }),
        h('label', { style: 'display:flex;align-items:center;margin-top:8px;' }, [
          h('input', {
            type: 'checkbox',
            checked: overwriteInput.value,
            onChange: (e: Event) => { overwriteInput.value = (e.target as HTMLInputElement).checked },
          }),
          h('span', { style: 'margin-left:6px;' }, '覆盖同名文件'),
        ]),
      ]),
      '传输文件到设备',
      { confirmButtonText: '选择文件…', cancelButtonText: '取消' },
    )
  } catch {
    return // 用户取消，不写回记忆
  }
  const targetDir = dirInput.value
  if (!targetDir.startsWith('/')) {
    ElMessage.warning('目录必须是绝对路径（以 / 开头）')
    return
  }
  try {
    await api.set_remembered_path(UPLOAD_TARGET_DIR_KEY, targetDir)
  } catch { /* 记忆失败不阻塞上传 */ }
  try {
    await api.set_remembered_path(UPLOAD_OVERWRITE_KEY, overwriteInput.value ? '1' : '0')
  } catch { /* 记忆失败不阻塞上传 */ }
  uploading.value = true
  try {
    const res = await api.upload_files(props.device.id, targetDir, overwriteInput.value)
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
