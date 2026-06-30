<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import type { DeviceForm } from '@/types/device'
import { useDevices } from '@/composables/useDevices'
import DeviceItem from './DeviceItem.vue'
import DeviceDetail from './DeviceDetail.vue'
import BatchActions from './BatchActions.vue'

const collapsed = ref(false)
function toggleCollapse() { collapsed.value = !collapsed.value }

const {
  devices, selectedIds, hasSelection,
  addDevice, syncAddDevice, removeDevice,
  connectDevice, disconnectDevice, loadDevices,
  toggleSelect, selectAll, clearSelection,
  batchConnect, batchDisconnect, batchRemove,
  startPolling, stopPolling,
} = useDevices()

// 添加设备对话框
const showAddDialog = ref(false)
const newDevice = ref<DeviceForm>({ name: '', ip: '', port: 9319 })

// 等待 pywebview JS bridge 注入后加载设备列表并启动轮询
onMounted(async () => {
  if (!window.pywebview?.api) {
    // pywebview 还在异步注入 bridge，等 pywebviewready 事件或超时
    await Promise.race([
      new Promise<void>(resolve => {
        const handler = () => { window.removeEventListener('pywebviewready', handler); resolve() }
        window.addEventListener('pywebviewready', handler)
      }),
      new Promise(resolve => setTimeout(resolve, 3000)), // 3 秒超时
    ])
  }
  if (window.pywebview?.api) {
    await loadDevices()
    startPolling(3000)
  }
})
onUnmounted(() => stopPolling())

// 选中设备的在线/离线计数
const selectedOnlineCount = computed(() =>
  devices.value.filter(d => selectedIds.value.has(d.id) && d.status === 'online').length
)
const selectedOfflineCount = computed(() =>
  devices.value.filter(d => selectedIds.value.has(d.id) && d.status !== 'online').length
)
async function handleAdd() {
  if (!newDevice.value.name || !newDevice.value.ip) return
  const form = { ...newDevice.value }
  showAddDialog.value = false
  newDevice.value = { name: '', ip: '', port: 9319 }

  const deviceId = await syncAddDevice(form)
  if (deviceId) {
    await connectDevice(deviceId)
  }
}
</script>

<template>
  <!-- 面板 -->
  <div class="device-panel" :class="{ collapsed }">
    <div class="panel-header">
      <span v-if="!collapsed" class="panel-title">🔌 设备 ({{ devices.length }})</span>
      <div v-if="!collapsed" class="panel-hdr-actions">
        <el-button link size="small" @click="selectAll">全选</el-button>
        <el-button v-if="hasSelection" link size="small" @click="clearSelection">取消</el-button>
        <el-button link size="small" @click="showAddDialog = true">＋</el-button>
      </div>
      <el-button v-if="collapsed" link size="small" @click="showAddDialog = true">＋</el-button>
    </div>

    <div v-if="!collapsed" class="device-list">
      <DeviceItem
        v-for="dev in devices" :key="dev.id"
        :device="dev" :selected="selectedIds.has(dev.id)"
        @toggle-select="toggleSelect"
        @disconnect="disconnectDevice"
        @reconnect="connectDevice"
        @cancel-reconnect="disconnectDevice"
        @remove="removeDevice"
      />
      <div v-if="devices.length === 0" class="empty-hint">暂无设备，点击 ＋ 添加</div>
    </div>

    <div v-if="collapsed" class="collapsed-icons">
      <el-popover
        v-for="dev in devices" :key="dev.id"
        trigger="hover"
        placement="right-start"
        :width="260"
        :show-arrow="false"
        :offset="8"
        :show-after="200"
        popper-class="device-popover"
      >
        <template #reference>
          <span
            class="icon-dot"
            :class="`text-${dev.status === 'online' ? 'success' : dev.status === 'reconnecting' ? 'warning' : 'danger'}`"
          >●</span>
        </template>
        <DeviceDetail
          :device="dev"
          @disconnect="disconnectDevice"
          @reconnect="connectDevice"
          @cancel-reconnect="disconnectDevice"
          @remove="removeDevice"
        />
      </el-popover>
    </div>

    <BatchActions
      v-if="!collapsed"
      :selected-count="selectedIds.size"
      :online-count="selectedOnlineCount"
      :offline-count="selectedOfflineCount"
      @batch-connect="batchConnect"
      @batch-disconnect="batchDisconnect"
      @batch-remove="batchRemove"
    />

    <div class="collapse-toggle" @click="toggleCollapse">
      {{ collapsed ? '▶' : '◀' }}
    </div>
  </div>

  <!-- 添加设备对话框 -->
  <el-dialog v-model="showAddDialog" title="添加设备" width="360px">
    <el-form :model="newDevice" label-position="top">
      <el-form-item label="设备名称">
        <el-input v-model="newDevice.name" placeholder="如 Pixel 6" />
      </el-form-item>
      <el-form-item label="IP 地址">
        <el-input v-model="newDevice.ip" placeholder="192.168.1.100" />
      </el-form-item>
      <el-form-item label="端口">
        <el-input-number v-model="newDevice.port" :min="1" :max="65535" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="showAddDialog = false">取消</el-button>
      <el-button type="primary" @click="handleAdd" :disabled="!newDevice.name || !newDevice.ip">添加</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.device-panel {
  width: 220px; background: var(--el-bg-color);
  display: flex; flex-direction: column;
  height: 100%; position: relative; flex-shrink: 0;
  transition: width var(--el-transition-duration);
}
.device-panel.collapsed { width: 40px; }
.panel-header {
  padding: 10px 12px; display: flex; justify-content: space-between;
  align-items: center; border-bottom: 1px solid var(--el-border-color-light);
}
.panel-title {
  font-weight: 600; color: var(--el-text-color-primary);
  font-size: var(--el-font-size-base);
}
.panel-hdr-actions { display: flex; gap: 4px; align-items: center; }
.device-list {
  flex: 1; padding: 6px; display: flex; flex-direction: column;
  gap: 2px; overflow-y: auto;
}
.empty-hint {
  color: var(--el-text-color-placeholder); font-size: var(--el-font-size-extra-small);
  text-align: center; padding: 20px 0;
}
.collapsed-icons {
  flex: 1; display: flex; flex-direction: column;
  align-items: center; gap: 8px; padding-top: 8px;
}
.icon-dot { font-size: 14px; cursor: pointer; }
.text-success { color: var(--el-color-success); }
.text-warning { color: var(--el-color-warning); }
.text-danger  { color: var(--el-color-danger); }

.collapse-toggle {
  position: absolute; right: -14px; top: 50%; transform: translateY(-50%);
  width: 18px; height: 36px;
  background: var(--el-bg-color-overlay);
  border: 1px solid var(--el-border-color);
  border-radius: 0 var(--el-border-radius-base) var(--el-border-radius-base) 0;
  cursor: pointer; color: var(--el-text-color-secondary);
  font-size: 9px;
  display: flex; align-items: center; justify-content: center; z-index: 5;
}
.collapse-toggle:hover { background: var(--el-fill-color); }
</style>
