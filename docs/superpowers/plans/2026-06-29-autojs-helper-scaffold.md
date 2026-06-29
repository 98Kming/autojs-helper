# autojs-helper 项目脚手架 + 连接模块 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 搭建 pywebview + Vue 3 + Element Plus 桌面应用骨架，实现设备连接模块（左侧面板 + 悬浮详情 + 批量操作 + 断线重连）

**架构：** Python 层用 pywebview 创建桌面窗口并加载 Vue SPA；Vue 3 前端通过 `window.pywebview.api` 调用 Python API；状态管理用 Vue composable（useDevices）

**技术栈：** pywebview + Vue 3 + Element Plus + Vite + TypeScript + uv

---

## 文件结构

```
autojs-helper/
├── pyproject.toml                # Python 项目配置
├── main.py                       # 入口：创建 pywebview 窗口
├── .gitignore
├── app/
│   ├── __init__.py
│   └── api.py                    # 暴露给 JS 的 Python API（设备管理）
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── index.html
│   └── src/
│       ├── main.ts               # Vue 应用入口
│       ├── App.vue               # 两栏布局外壳
│       ├── env.d.ts              # pywebview 类型声明
│       ├── components/
│       │   ├── DevicePanel.vue   # 左栏设备面板容器
│       │   ├── DeviceItem.vue    # 单个设备条目
│       │   ├── DeviceDetail.vue  # hover 悬浮详情卡片
│       │   ├── BatchActions.vue  # 底部批量操作栏
│       │   └── WorkArea.vue      # 右栏工作区占位
│       ├── composables/
│       │   └── useDevices.ts     # 设备状态管理
│       └── types/
│           └── device.ts         # Device 类型定义
└── tests/
    ├── __init__.py
    └── test_api.py               # Python API 单元测试
```

---

### 任务 1：Python 项目脚手架

**文件：**
- 创建：`pyproject.toml`
- 创建：`main.py`
- 创建：`app/__init__.py`
- 创建：`tests/__init__.py`

- [ ] **步骤 1：编写 pyproject.toml**

```toml
[project]
name = "autojs-helper"
version = "0.1.0"
description = "AI-AutoJS 重写版 — pywebview + Vue3 桌面工具"
requires-python = ">=3.10"
dependencies = [
    "pywebview>=5.0",
]

[project.scripts]
autojs-helper = "main:main"

[tool.uv]
dev-dependencies = [
    "pytest>=8.0",
]
```

- [ ] **步骤 2：创建 main.py 骨架**

```python
"""autojs-helper 桌面应用入口"""

import os
import sys
import webview
from app.api import DeviceAPI


def get_frontend_url():
    """根据环境选择 Vite dev server 或构建产物"""
    dev_url = "http://localhost:5173"
    dist_dir = os.path.join(os.path.dirname(__file__), "dist", "index.html")
    if os.path.exists(dist_dir):
        return f"file:///{dist_dir.replace(os.sep, '/')}"
    return dev_url


def main():
    api = DeviceAPI()
    url = get_frontend_url()
    window = webview.create_window(
        title="AI-AutoJS",
        url=url,
        js_api=api,
        width=1280,
        height=800,
        min_size=(900, 600),
    )
    webview.start(debug="--debug" in sys.argv)


if __name__ == "__main__":
    main()
```

- [ ] **步骤 3：创建空 __init__.py**

`app/__init__.py` 和 `tests/__init__.py` — 空文件

- [ ] **步骤 4：初始化 uv 并验证**

```bash
cd f:\ideaProject\autojs-helper
uv sync
uv run python -c "import webview; print('pywebview OK')"
```

预期：输出 `pywebview OK`

- [ ] **步骤 5：Commit**

```bash
git add pyproject.toml main.py app/__init__.py tests/__init__.py uv.lock
git commit -m "chore: Python 项目脚手架 — pywebview + uv"
```

---

### 任务 2：Vue 3 + Vite + Element Plus 脚手架

**文件：**
- 创建：`frontend/package.json`
- 创建：`frontend/vite.config.ts`
- 创建：`frontend/tsconfig.json`
- 创建：`frontend/index.html`
- 创建：`frontend/src/main.ts`
- 创建：`frontend/src/env.d.ts`

- [ ] **步骤 1：创建 package.json**

```json
{
  "name": "autojs-helper-frontend",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "vue-tsc && vite build",
    "preview": "vite preview"
  },
  "dependencies": {
    "vue": "^3.4.0",
    "element-plus": "^2.8.0",
    "@element-plus/icons-vue": "^2.3.1"
  },
  "devDependencies": {
    "@vitejs/plugin-vue": "^5.1.0",
    "typescript": "^5.5.0",
    "vite": "^5.4.0",
    "vue-tsc": "^2.0.0"
  }
}
```

- [ ] **步骤 2：创建 vite.config.ts**

```typescript
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import path from 'path'

export default defineConfig({
  plugins: [vue()],
  base: './',
  resolve: {
    alias: { '@': path.resolve(__dirname, 'src') },
  },
  build: {
    outDir: '../dist',
    emptyOutDir: true,
  },
  server: {
    port: 5173,
  },
})
```

- [ ] **步骤 3：创建 tsconfig.json**

```json
{
  "compilerOptions": {
    "target": "ES2020",
    "module": "ESNext",
    "moduleResolution": "bundler",
    "strict": true,
    "jsx": "preserve",
    "resolveJsonModule": true,
    "isolatedModules": true,
    "esModuleInterop": true,
    "lib": ["ES2020", "DOM", "DOM.Iterable"],
    "skipLibCheck": true,
    "noEmit": true,
    "paths": { "@/*": ["./src/*"] },
    "baseUrl": "."
  },
  "include": ["src/**/*.ts", "src/**/*.d.ts", "src/**/*.vue"]
}
```

- [ ] **步骤 4：创建 index.html**

```html
<!DOCTYPE html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>AI-AutoJS</title>
  </head>
  <body>
    <div id="app"></div>
    <script type="module" src="/src/main.ts"></script>
  </body>
</html>
```

- [ ] **步骤 5：创建 src/main.ts**

```typescript
import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import App from './App.vue'

const app = createApp(App)
app.use(ElementPlus)
app.mount('#app')
```

- [ ] **步骤 6：创建 src/env.d.ts**

```typescript
/// <reference types="vite/client" />

declare module '*.vue' {
  import type { DefineComponent } from 'vue'
  const component: DefineComponent<object, object, unknown>
  export default component
}

interface PywebviewAPI {
  add_device: (name: string, ip: string, port: number) => Promise<Record<string, unknown>>
  remove_device: (device_id: string) => Promise<void>
  list_devices: () => Promise<Record<string, unknown>[]>
  get_device: (device_id: string) => Promise<Record<string, unknown> | null>
  set_active: (device_id: string) => Promise<void>
  get_active_device: () => Promise<Record<string, unknown> | null>
}

interface Window {
  pywebview: { api: PywebviewAPI }
}
```

- [ ] **步骤 7：安装依赖并验证**

```bash
cd f:\ideaProject\autojs-helper\frontend
npm install
npx vue-tsc --noEmit
```

预期：无类型错误

- [ ] **步骤 8：Commit**

```bash
git add frontend/package.json frontend/package-lock.json frontend/vite.config.ts frontend/tsconfig.json frontend/index.html frontend/src/main.ts frontend/src/env.d.ts
git commit -m "chore: Vue3 + Vite + Element Plus 脚手架"
```

---

### 任务 3：TypeScript 类型定义

**文件：**
- 创建：`frontend/src/types/device.ts`

- [ ] **步骤 1：编写 Device 类型**

```typescript
/** 设备连接状态 */
export type DeviceStatus = 'online' | 'offline' | 'reconnecting'

/** 设备信息 */
export interface DeviceInfo {
  id: string
  name: string
  ip: string
  port: number
  status: DeviceStatus
  isActive: boolean
  latency: number | null
  resolution: string | null
  autojsVersion: string | null
  onlineDuration: number | null
  reconnectRetry: number
  reconnectMax: number
  autoReconnect: boolean
}

/** 新建设备表单 */
export interface DeviceForm {
  name: string
  ip: string
  port: number
}
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/types/
git commit -m "feat: 添加 Device TypeScript 类型定义"
```

---

### 任务 4：useDevices 状态管理 Composable

**文件：**
- 创建：`frontend/src/composables/useDevices.ts`

- [ ] **步骤 1：编写 useDevices.ts**

```typescript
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
    addDevice, setActive, removeDevice, updateDevice,
    connectDevice, disconnectDevice,
    toggleSelect, selectAll, clearSelection,
    batchConnect, batchDisconnect, batchRemove,
  }
}
```

- [ ] **步骤 2：验证编译**

```bash
cd f:\ideaProject\autojs-helper\frontend
npx vue-tsc --noEmit
```

预期：无类型错误

- [ ] **步骤 3：Commit**

```bash
git add frontend/src/composables/useDevices.ts
git commit -m "feat: 添加 useDevices 状态管理 composable"
```

---

### 任务 5：DeviceItem 组件

**文件：**
- 创建：`frontend/src/components/DeviceItem.vue`

- [ ] **步骤 1：编写 DeviceItem.vue**

```vue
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
```

- [ ] **步骤 2：验证编译**

```bash
cd f:\ideaProject\autojs-helper\frontend
npx vue-tsc --noEmit
```

- [ ] **步骤 3：Commit**

```bash
git add frontend/src/components/DeviceItem.vue
git commit -m "feat: 添加 DeviceItem 设备条目组件"
```

---

### 任务 6：DeviceDetail 悬浮详情卡片

**文件：**
- 创建：`frontend/src/components/DeviceDetail.vue`

- [ ] **步骤 1：编写 DeviceDetail.vue**

```vue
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
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/components/DeviceDetail.vue
git commit -m "feat: 添加 DeviceDetail 悬浮详情卡片组件"
```

---

### 任务 7：BatchActions 批量操作栏

**文件：**
- 创建：`frontend/src/components/BatchActions.vue`

- [ ] **步骤 1：编写 BatchActions.vue**

```vue
<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ selectedCount: number }>()

const emit = defineEmits<{
  batchConnect: []
  batchDisconnect: []
  batchRemove: []
}>()

const visible = computed(() => props.selectedCount > 0)
</script>

<template>
  <div v-if="visible" class="batch-bar">
    <span class="batch-label">📦 已选 {{ selectedCount }} 台</span>
    <div class="batch-buttons">
      <el-button size="small" type="primary" @click="emit('batchConnect')">
        ⚡ 连接
      </el-button>
      <el-button size="small" @click="emit('batchDisconnect')">
        🔌 断开
      </el-button>
      <el-button size="small" type="danger" @click="emit('batchRemove')">
        ✕ 删除
      </el-button>
    </div>
  </div>
</template>

<style scoped>
.batch-bar {
  border-top: 1px solid #2a2a3e; padding: 8px 10px;
  display: flex; flex-direction: column; gap: 4px; background: #1a1a2e;
}
.batch-label { color: #4fc3f7; font-size: 10px; font-weight: 600; }
.batch-buttons { display: flex; gap: 4px; }
</style>
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/components/BatchActions.vue
git commit -m "feat: 添加 BatchActions 批量操作栏组件"
```

---

### 任务 8：DevicePanel 设备面板容器（含收缩+悬浮+批量）

**文件：**
- 创建：`frontend/src/components/DevicePanel.vue`

- [ ] **步骤 1：编写 DevicePanel.vue**

```vue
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
        :style="{ color: dev.status === 'online' ? '#4caf50' : dev.status === 'reconnecting' ? '#ff9800' : '#f44336' }"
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
  width: 220px; background: #1a1a2e; display: flex; flex-direction: column;
  height: 100%; position: relative; flex-shrink: 0; transition: width 0.2s;
}
.device-panel.collapsed { width: 40px; }
.panel-header {
  padding: 10px 12px; display: flex; justify-content: space-between;
  align-items: center; border-bottom: 1px solid #2a2a3e;
}
.panel-title { font-weight: 600; color: #e0e0e0; font-size: 12px; }
.panel-hdr-actions { display: flex; gap: 4px; align-items: center; }
.device-list { flex: 1; padding: 6px; display: flex; flex-direction: column; gap: 2px; overflow-y: auto; }
.empty-hint { color: #555; font-size: 11px; text-align: center; padding: 20px 0; }
.collapsed-icons { flex: 1; display: flex; flex-direction: column; align-items: center; gap: 8px; padding-top: 8px; }
.icon-dot { font-size: 14px; cursor: pointer; }
.collapse-toggle {
  position: absolute; right: -14px; top: 50%; transform: translateY(-50%);
  width: 18px; height: 36px; background: #333; border: 1px solid #555;
  border-radius: 0 4px 4px 0; cursor: pointer; color: #aaa; font-size: 9px;
  display: flex; align-items: center; justify-content: center; z-index: 5;
}
.hover-wrapper { position: fixed; z-index: 9999; pointer-events: auto; }
</style>
```

- [ ] **步骤 2：验证编译**

```bash
cd f:\ideaProject\autojs-helper\frontend
npx vue-tsc --noEmit
```

- [ ] **步骤 3：Commit**

```bash
git add frontend/src/components/DevicePanel.vue
git commit -m "feat: 添加 DevicePanel 容器（收缩+悬浮详情+批量+添加对话框）"
```

---

### 任务 9：WorkArea 占位 + App.vue 两栏布局

**文件：**
- 创建：`frontend/src/components/WorkArea.vue`
- 修改：`frontend/src/App.vue`（替换默认内容）

- [ ] **步骤 1：编写 WorkArea.vue**

```vue
<template>
  <div class="work-area">工作区 — 待后续设计</div>
</template>

<style scoped>
.work-area {
  flex: 1; background: #1e1e2e;
  display: flex; align-items: center; justify-content: center;
  color: #444; font-size: 14px;
}
</style>
```

- [ ] **步骤 2：编写 App.vue**

```vue
<script setup lang="ts">
import DevicePanel from './components/DevicePanel.vue'
import WorkArea from './components/WorkArea.vue'
</script>

<template>
  <div class="app-shell">
    <DevicePanel />
    <WorkArea />
  </div>
</template>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body, #app { height: 100%; overflow: hidden; }
body { font-family: -apple-system, 'Microsoft YaHei', sans-serif; background: #12121a; color: #e0e0e0; }
</style>

<style scoped>
.app-shell { display: flex; height: 100vh; }
</style>
```

- [ ] **步骤 3：启动 Vite 验证**

```bash
cd f:\ideaProject\autojs-helper\frontend
npx vite --host 0.0.0.0
```

验证清单：
- [ ] 左侧设备面板 220px，空列表 +"暂无设备"
- [ ] 点击 ＋ 弹出添加设备对话框
- [ ] 添加设备后出现在列表中，带勾选框和状态
- [ ] hover 设备 → 悬浮详情跟随鼠标
- [ ] 勾选设备 → 底部批量操作栏
- [ ] ◀ 按钮收缩为 40px 图标条，▶ 展开

- [ ] **步骤 4：Commit**

```bash
git add frontend/src/components/WorkArea.vue frontend/src/App.vue
git commit -m "feat: App.vue 两栏布局 + WorkArea 占位"
```

---

### 任务 10：Python API 层

**文件：**
- 创建：`app/api.py`
- 创建：`tests/test_api.py`

- [ ] **步骤 1：编写 app/api.py**

```python
"""暴露给前端 JS 的 Python 设备管理 API"""

from dataclasses import dataclass, field, asdict
from typing import Optional
import uuid


@dataclass
class DeviceInfo:
    id: str
    name: str
    ip: str
    port: int
    status: str = "offline"
    is_active: bool = False
    latency: Optional[int] = None
    resolution: Optional[str] = None
    autojs_version: Optional[str] = None
    online_duration: Optional[int] = None
    reconnect_retry: int = 0
    reconnect_max: int = 10
    auto_reconnect: bool = True

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "ip": self.ip,
            "port": self.port,
            "status": self.status,
            "isActive": self.is_active,
            "latency": self.latency,
            "resolution": self.resolution,
            "autojsVersion": self.autojs_version,
            "onlineDuration": self.online_duration,
            "reconnectRetry": self.reconnect_retry,
            "reconnectMax": self.reconnect_max,
            "autoReconnect": self.auto_reconnect,
        }


class DeviceAPI:
    """设备管理 API，通过 window.pywebview.api 暴露给前端"""

    def __init__(self):
        self._devices: dict[str, DeviceInfo] = {}
        self._active_device_id: Optional[str] = None

    def add_device(self, name: str, ip: str, port: int) -> dict:
        dev = DeviceInfo(
            id=f"dev_{uuid.uuid4().hex[:12]}",
            name=name, ip=ip, port=port,
        )
        if not self._devices:
            dev.is_active = True
            self._active_device_id = dev.id
        self._devices[dev.id] = dev
        return dev.to_dict()

    def remove_device(self, device_id: str) -> None:
        if device_id not in self._devices:
            return
        was_active = self._devices[device_id].is_active
        del self._devices[device_id]
        if was_active and self._devices:
            first = next(iter(self._devices.values()))
            first.is_active = True
            self._active_device_id = first.id

    def list_devices(self) -> list[dict]:
        return [d.to_dict() for d in self._devices.values()]

    def get_device(self, device_id: str) -> Optional[dict]:
        dev = self._devices.get(device_id)
        return dev.to_dict() if dev else None

    def set_active(self, device_id: str) -> None:
        for d in self._devices.values():
            d.is_active = (d.id == device_id)
        self._active_device_id = device_id

    def get_active_device(self) -> Optional[dict]:
        if self._active_device_id:
            return self.get_device(self._active_device_id)
        return None
```

- [ ] **步骤 2：编写 tests/test_api.py**

```python
"""DeviceAPI 单元测试"""
from app.api import DeviceAPI


def test_add_device():
    api = DeviceAPI()
    dev = api.add_device("Test Phone", "192.168.1.1", 9317)
    assert dev["name"] == "Test Phone"
    assert dev["ip"] == "192.168.1.1"
    assert dev["port"] == 9317
    assert dev["status"] == "offline"
    assert dev["isActive"] is True


def test_add_multiple_devices():
    api = DeviceAPI()
    d1 = api.add_device("Phone A", "192.168.1.1", 9317)
    d2 = api.add_device("Phone B", "192.168.1.2", 9317)
    assert d1["isActive"] is True
    assert d2["isActive"] is False
    assert len(api.list_devices()) == 2


def test_remove_active_device():
    api = DeviceAPI()
    d1 = api.add_device("Phone A", "192.168.1.1", 9317)
    d2 = api.add_device("Phone B", "192.168.1.2", 9317)
    api.remove_device(d1["id"])
    remaining = api.list_devices()
    assert len(remaining) == 1
    assert remaining[0]["isActive"] is True


def test_set_active():
    api = DeviceAPI()
    d1 = api.add_device("Phone A", "192.168.1.1", 9317)
    d2 = api.add_device("Phone B", "192.168.1.2", 9317)
    api.set_active(d2["id"])
    assert api.get_device(d1["id"])["isActive"] is False
    assert api.get_device(d2["id"])["isActive"] is True


def test_get_active_device():
    api = DeviceAPI()
    api.add_device("Phone A", "192.168.1.1", 9317)
    dev = api.add_device("Phone B", "192.168.1.2", 9317)
    api.set_active(dev["id"])
    active = api.get_active_device()
    assert active["name"] == "Phone B"
```

- [ ] **步骤 3：运行测试**

```bash
cd f:\ideaProject\autojs-helper
uv run python -m pytest tests/test_api.py -v
```

预期：5 tests PASS

- [ ] **步骤 4：Commit**

```bash
git add app/api.py tests/test_api.py
git commit -m "feat: DeviceAPI Python 设备管理接口 + 单元测试"
```

---

### 任务 11：最终整合 — .gitignore + 全量验证

**文件：**
- 创建：`.gitignore`

- [ ] **步骤 1：创建 .gitignore**

```
__pycache__/
*.pyc
.venv/
dist/
node_modules/
.superpowers/
*.egg-info/
.env
.DS_Store
```

- [ ] **步骤 2：全量验证**

```bash
# Python 测试
cd f:\ideaProject\autojs-helper
uv run python -m pytest tests/ -v

# TypeScript 类型检查
cd frontend
npx vue-tsc --noEmit

# Vite 构建
npm run build
```

三项全部通过 → 验证完成

- [ ] **步骤 3：Commit**

```bash
git add .gitignore
git commit -m "chore: .gitignore + 全量验证通过"
```

---

## 自检

### 规格覆盖

| 规格需求 | 对应任务 |
|----------|----------|
| pywebview + Vue3 + Element Plus + Vite + uv | 任务 1, 2 |
| 两栏布局（左 220px，右自适应） | 任务 9 |
| 左侧面板可收缩（220px ↔ 40px） | 任务 8 |
| 设备三种状态（在线/离线/重连中 + 色条） | 任务 4, 5 |
| 常驻勾选框 | 任务 5 |
| hover 跟随鼠标悬浮详情 | 任务 6, 8 |
| click 仅展示详情 | 任务 5（emit 不含 setActive） |
| 批量操作（连接/断开/删除，无并发限制） | 任务 7, 4 |
| 断线自动重连状态展示 | 任务 4, 5, 6 |
| 添加设备对话框 | 任务 8 |
| Python API 层 | 任务 10 |
| 生产模式构建 | 任务 1（main.py get_frontend_url）+ 任务 11（npm run build） |

### 占位符

- `useDevices.ts` 的 `connectDevice` 中 `TODO: 实际 WebSocket 连接逻辑后续实现` — 范围边界（当前只做 UI + 状态管理，WebSocket 后续实现）
- 其余无占位符

### 类型一致性

- `DeviceInfo` 接口在类型定义（任务 3）、composable（任务 4）、所有组件（任务 5-8）、Python API（任务 10）间保持一致
- camelCase 属性名（`isActive`, `autojsVersion` 等）前后端统一
- emit 事件名与模板调用一致
