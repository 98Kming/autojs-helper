<script setup lang="ts">
import { ref } from 'vue'
import { useDevices } from '@/composables/useDevices'
import DeviceItem from './DeviceItem.vue'
import DeviceDetail from './DeviceDetail.vue'
import BatchActions from './BatchActions.vue'
import type { DeviceInfo } from '@/types/device'

const collapsed = ref(false)
function toggleCollapse() { collapsed.value = !collapsed.value }

const {
  devices, selectedIds, hasSelection,
  addDevice, setActive, removeDevice,
  connectDevice, disconnectDevice,
  toggleSelect, selectAll, clearSelection,
  batchConnect, batchDisconnect, batchRemove,
} = useDevices()

// 悬浮详情
const hoveredDevice = ref<DeviceInfo | null>(null)
const hoverPos = ref({ x: 0, y: 0 })
function onMouseEnter(d: DeviceInfo, e: MouseEvent) {
  hoveredDevice.value = d
  hoverPos.value = { x: e.clientX, y: e.clientY }
}
function onMouseMove(e: MouseEvent) { hoverPos.value = { x: e.clientX, y: e.clientY } }
function onMouseLeave() { hoveredDevice.value = null }

// 添加设备对话框
const showAddDialog = ref(false)
const newDevice = ref({ name: '', ip: '', port: 9317 })
function handleAdd() {
  if (!newDevice.value.name || !newDevice.value.ip) return
  addDevice({ ...newDevice.value })
  showAddDialog.value = false
  newDevice.value = { name: '', ip: '', port: 9317 }
}
</script>

<template>
  <!-- 悬浮详情（跟随鼠标） -->
  <Teleport to="body">
    <div
      v-if="hoveredDevice"
      class="hover-wrapper"
      :style="{ left: hoverPos.x + 12 + 'px', top: hoverPos.y - 10 + 'px' }"
    >
      <DeviceDetail
        :device="hoveredDevice"
        @set-active="id => { setActive(id); hoveredDevice = null }"
        @disconnect="id => { disconnectDevice(id); hoveredDevice = null }"
        @reconnect="id => { connectDevice(id); hoveredDevice = null }"
        @cancel-reconnect="id => { disconnectDevice(id); hoveredDevice = null }"
        @remove="id => { removeDevice(id); hoveredDevice = null }"
      />
    </div>
  </Teleport>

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
        @mouseenter="onMouseEnter(dev, $event)"
        @mousemove="onMouseMove"
        @mouseleave="onMouseLeave"
      />
      <div v-if="devices.length === 0" class="empty-hint">暂无设备，点击 ＋ 添加</div>
    </div>

    <div v-if="collapsed" class="collapsed-icons">
      <span
        v-for="dev in devices" :key="dev.id" class="icon-dot"
        :class="`text-${dev.status === 'online' ? 'success' : dev.status === 'reconnecting' ? 'warning' : 'danger'}`"
        @mouseenter="onMouseEnter(dev, $event)"
        @mousemove="onMouseMove"
        @mouseleave="onMouseLeave"
      >●</span>
    </div>

    <BatchActions
      v-if="!collapsed"
      :selected-count="selectedIds.size"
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

.hover-wrapper { position: fixed; z-index: 9999; pointer-events: auto; }
</style>
