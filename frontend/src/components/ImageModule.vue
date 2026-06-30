<template>
  <div class="image-module">
    <!-- 左栏：图片列表 -->
    <div class="image-list">
      <div class="panel-header">
        图片列表
        <span class="count">3 张</span>
      </div>
      <div class="list-items">
        <div v-for="img in images" :key="img.id"
          :class="['list-item', { active: selectedId === img.id }]"
          @click="selectedId = img.id">
          <div class="item-name">📷 {{ img.name }}</div>
          <div class="item-meta">{{ img.width }}×{{ img.height }} · {{ img.time }}</div>
        </div>
      </div>
    </div>

    <!-- 中栏：图片预览 -->
    <div class="image-preview">
      <!-- 无图片时显示占位符 -->
      <div v-if="!selectedImage" class="preview-placeholder">
        <div class="preview-icon">🖼️</div>
        <div class="preview-name">选择图片后预览</div>
      </div>
      <!-- 图片容器 -->
      <div v-else ref="previewContainerRef" class="preview-container">
        <img ref="previewImgRef" :src="selectedImage.dataUrl"
          class="preview-image"
          :style="previewImageStyle"
          draggable="false"
          @wheel.prevent="onWheel"
          @mousedown.prevent="onMouseDown"
          @mousemove="onMouseMove"
          @mouseup="onMouseUp"
          @mouseleave="onMouseLeave"
          @dblclick.prevent="resetZoom">
        <div class="info-bar" v-if="selectedImage">
          <div class="info-row">
            <label class="magnifier-toggle">
              <el-checkbox v-model="magnifierEnabled" size="small" /> 放大镜
            </label>
            <span class="size-info">
              原图 {{ selectedImage.width }}×{{ selectedImage.height }}
              <span v-if="zoomLevel !== 1" class="scaled-size">
                缩放 {{ Math.round(selectedImage.width * zoomLevel) }}×{{ Math.round(selectedImage.height * zoomLevel) }}
              </span>
            </span>
          </div>
          <div class="info-row zoom-row">
            <button class="zoom-btn" @click="zoomOut" :disabled="zoomLevel <= MIN_ZOOM">−</button>
            <span class="zoom-label">{{ Math.round(zoomLevel * 100) }}%</span>
            <button class="zoom-btn" @click="zoomIn" :disabled="zoomLevel >= MAX_ZOOM">+</button>
            <button class="zoom-btn fit-btn" @click="resetZoom" title="适应窗口">⊡</button>
          </div>
        </div>
      </div>
    </div>

    <!-- 右栏：功能栏（可折叠） -->
    <div class="function-panel">
      <!-- 固定切换条 -->
      <div class="toggle-bar" @click="panelCollapsed = !panelCollapsed" title="切换功能面板">
        <span>{{ panelCollapsed ? '▶' : '◀' }}</span>
      </div>
      <!-- 内容面板 -->
      <div :class="['content-panel', { collapsed: panelCollapsed }]">
        <div class="panel-body">
          <div class="panel-header">功能</div>
          <div class="function-buttons">
            <button v-for="fn in functions" :key="fn.key"
              :class="['fn-btn', { active: activeFn === fn.key }]"
              @click="activeFn = fn.key">
              {{ fn.icon }} {{ fn.label }}
            </button>
          </div>
          <div class="params-area">
            <div class="param-group">
              <label class="param-label">截图方式</label>
              <el-select v-model="params.method" size="small" placeholder="全屏截图">
                <el-option label="全屏截图" value="full" />
                <el-option label="区域截图" value="region" />
              </el-select>
            </div>
            <div class="param-group">
              <label class="param-label">图片质量</label>
              <el-select v-model="params.quality" size="small" placeholder="高 (100%)">
                <el-option label="高 (100%)" value="100" />
                <el-option label="中 (80%)" value="80" />
                <el-option label="低 (50%)" value="50" />
              </el-select>
            </div>
          </div>
          <div class="exec-area">
            <div class="param-group">
              <label class="param-label">文件名</label>
              <el-input v-model="params.filename" size="small" placeholder="screenshot_01" />
            </div>
            <el-button type="primary" size="small" class="exec-btn">▶ 执行</el-button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'

const panelCollapsed = ref(false)
const selectedId = ref('1')
const activeFn = ref('screenshot')

// 生成彩色占位图 data URL
function generatePlaceholder(name: string, w: number, h: number): string {
  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')!
  const hue = Math.abs(name.split('').reduce((a, c) => a + c.charCodeAt(0), 0)) % 360
  const grad = ctx.createLinearGradient(0, 0, w, h)
  grad.addColorStop(0, `hsl(${hue}, 60%, 60%)`)
  grad.addColorStop(1, `hsl(${(hue + 60) % 360}, 60%, 40%)`)
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, w, h)
  // 绘制网格和文字方便观察缩放
  ctx.strokeStyle = 'rgba(255,255,255,0.3)'
  ctx.lineWidth = 1
  for (let x = 0; x < w; x += 50) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke() }
  for (let y = 0; y < h; y += 50) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke() }
  ctx.fillStyle = 'white'
  ctx.font = `${Math.min(w, h) * 0.06}px sans-serif`
  ctx.textAlign = 'center'
  ctx.fillText(`${name}\n${w}×${h}`, w/2, h/2)
  return canvas.toDataURL()
}

interface ImageItem {
  id: string
  name: string
  width: number
  height: number
  time: string
  dataUrl: string
}

const images: ImageItem[] = [
  { id: '1', name: 'screenshot_01.png', width: 1920, height: 1080, time: '今天 14:30', dataUrl: '' },
  { id: '2', name: 'screenshot_02.png', width: 1920, height: 1080, time: '今天 14:28', dataUrl: '' },
  { id: '3', name: 'screenshot_03.png', width: 1280, height: 720, time: '昨天 09:15', dataUrl: '' },
]

// 初始化占位图
images.forEach(img => { img.dataUrl = generatePlaceholder(img.name, img.width, img.height) })

// 预览状态
const selectedImage = ref<ImageItem | null>(null)
const previewLoaded = ref(false)

// 监听列表点击
watch(selectedId, (id) => {
  const img = images.find(i => i.id === id)
  if (img) {
    selectedImage.value = img
    previewLoaded.value = true
  }
})

// 初始化选中第一张
selectedImage.value = images[0]
previewLoaded.value = true

// refs
const previewContainerRef = ref<HTMLDivElement | null>(null)
const previewImgRef = ref<HTMLImageElement | null>(null)

// 缩放与偏移状态
const zoomLevel = ref(1)
const fitZoomValue = ref(1)
const centerOffset = ref({ x: 0, y: 0 })
const panOffset = ref({ x: 0, y: 0 })
const magnifierEnabled = ref(false)

const MIN_ZOOM = 0.2
const MAX_ZOOM = 10.0
const ZOOM_STEP = 1.15

// 计算居中偏移
function calcCenterOffset(z: number): { x: number, y: number } {
  const container = previewContainerRef.value
  if (!container || !selectedImage.value) return { x: 0, y: 0 }
  const cw = container.clientWidth
  const ch = container.clientHeight
  const iw = selectedImage.value.width * z
  const ih = selectedImage.value.height * z
  return {
    x: (cw - iw) / 2,
    y: (ch - ih) / 2,
  }
}

// 重置视图
function resetView() {
  if (!selectedImage.value) return
  const container = previewContainerRef.value
  if (!container) return
  const cw = container.clientWidth
  const ch = container.clientHeight
  const fit = Math.min(cw / selectedImage.value.width, ch / selectedImage.value.height, 1)
  fitZoomValue.value = fit
  zoomLevel.value = fit
  panOffset.value = { x: 0, y: 0 }
  centerOffset.value = calcCenterOffset(fit)
}

// 响应式 transform
const previewImageStyle = computed(() => {
  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  return {
    transform: `translate(${tx}px, ${ty}px) scale(${zoomLevel.value})`,
  }
})

// 监听选中变化
watch(selectedImage, () => {
  nextTick(() => resetView())
})

// ResizeObserver
let resizeObs: ResizeObserver | null = null
onMounted(() => {
  if (previewContainerRef.value) {
    // 首次加载时计算适配缩放值
    resetView()
    resizeObs = new ResizeObserver(() => {
      if (selectedImage.value) {
        centerOffset.value = calcCenterOffset(zoomLevel.value)
      }
    })
    resizeObs.observe(previewContainerRef.value)
  }
})
onUnmounted(() => { resizeObs?.disconnect() })

// 占位函数 — 后续任务实现
function onMouseDown(e: MouseEvent) {}
function onMouseMove(e: MouseEvent) {}
function onMouseUp(e: MouseEvent) {}
function onMouseLeave() {}

function onWheel(e: WheelEvent) {
  if (!selectedImage.value) return
  const factor = e.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP
  const newZoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoomLevel.value * factor))
  if (newZoom === zoomLevel.value) return

  const rect = previewContainerRef.value!.getBoundingClientRect()
  const mx = e.clientX - rect.left
  const my = e.clientY - rect.top

  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  const pixelX = (mx - tx) / zoomLevel.value
  const pixelY = (my - ty) / zoomLevel.value

  zoomLevel.value = newZoom
  centerOffset.value = calcCenterOffset(newZoom)

  const newTx = centerOffset.value.x + panOffset.value.x
  const newTy = centerOffset.value.y + panOffset.value.y
  const targetX = mx - pixelX * newZoom
  const targetY = my - pixelY * newZoom
  panOffset.value = {
    x: panOffset.value.x + (targetX - newTx),
    y: panOffset.value.y + (targetY - newTy),
  }
}

function zoomIn() {
  const newZoom = Math.min(MAX_ZOOM, zoomLevel.value + 0.15)
  applyZoomFromCenter(newZoom)
}

function zoomOut() {
  const newZoom = Math.max(MIN_ZOOM, zoomLevel.value - 0.15)
  applyZoomFromCenter(newZoom)
}

function resetZoom() {
  resetView()
}

function applyZoomFromCenter(newZoom: number) {
  if (!selectedImage.value || newZoom === zoomLevel.value) return
  const container = previewContainerRef.value!
  const mx = container.clientWidth / 2
  const my = container.clientHeight / 2

  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  const pixelX = (mx - tx) / zoomLevel.value
  const pixelY = (my - ty) / zoomLevel.value

  zoomLevel.value = newZoom
  centerOffset.value = calcCenterOffset(newZoom)

  const newTx = centerOffset.value.x + panOffset.value.x
  const newTy = centerOffset.value.y + panOffset.value.y
  panOffset.value = {
    x: panOffset.value.x + (mx - pixelX * newZoom - newTx),
    y: panOffset.value.y + (my - pixelY * newZoom - newTy),
  }
}

const functions = [
  { key: 'screenshot', label: '截图', icon: '📸' },
  { key: 'crop', label: '裁剪', icon: '✂️' },
  { key: 'grayscale', label: '灰度化', icon: '⚫' },
  { key: 'threshold', label: '阈值化', icon: '⬛' },
  { key: 'binary', label: '二值化', icon: '▣' },
  { key: 'recognize', label: '识图', icon: '👁️' },
]

const params = reactive({
  method: 'full',
  quality: '100',
  filename: '',
})
</script>

<style scoped>
.image-module {
  height: 100%; display: flex; overflow: hidden;
}

/* 左栏：图片列表 */
.image-list {
  width: 180px; min-width: 180px;
  background: var(--el-fill-color-light); border-left: 1px solid var(--el-border-color);
  border-right: 1px solid var(--el-border-color-light);
  display: flex; flex-direction: column;
}

.panel-header {
  padding: 10px 12px; font-size: 13px; font-weight: 600;
  border-bottom: 1px solid var(--el-border-color-light);
  display: flex; justify-content: space-between; align-items: center;
}
.panel-header .count { font-size: 11px; color: var(--el-text-color-disabled); }

.list-items { flex: 1; overflow: auto; padding: 8px; }

.list-item {
  padding: 8px; border-radius: 6px; cursor: pointer;
  margin-bottom: 4px; transition: background 0.2s;
}
.list-item:hover { background: var(--el-fill-color-light); }
.list-item.active { background: var(--el-color-primary-light-9); }

.item-name { font-size: 12px; font-weight: 500; color: var(--el-text-color-primary); }
.item-meta { font-size: 10px; color: var(--el-text-color-disabled); margin-top: 2px; }

/* 中栏：图片预览 */
.image-preview {
  flex: 1; background: var(--el-bg-color-page);
  position: relative; overflow: hidden;
}

.preview-placeholder {
  position: absolute; inset: 0;
  display: flex; flex-direction: column;
  align-items: center; justify-content: center;
}
.preview-icon { font-size: 48px; margin-bottom: 8px; }
.preview-name { font-size: 14px; color: var(--el-text-color-secondary); }
.preview-size { font-size: 12px; color: var(--el-text-color-disabled); margin-top: 4px; }

.preview-container {
  width: 100%; height: 100%;
  overflow: hidden;
  position: relative;
  cursor: grab;
}
.preview-container:active { cursor: grabbing; }

.preview-image {
  position: absolute;
  top: 0; left: 0;
  transform-origin: 0 0;
  image-rendering: auto;
}

.info-bar {
  position: absolute; bottom: 0; left: 0; right: 0;
  background: var(--el-bg-color);
  border-top: 1px solid var(--el-border-color-light);
  padding: 4px 12px;
  font-size: 12px;
  z-index: 10;
}
.info-row { display: flex; align-items: center; justify-content: space-between; height: 22px; }
.size-info { color: var(--el-text-color-secondary); }
.scaled-size { margin-left: 8px; color: var(--el-color-primary); }
.zoom-row { justify-content: center; gap: 8px; }
.zoom-btn {
  border: 1px solid var(--el-border-color-light);
  background: var(--el-fill-color);
  border-radius: 4px;
  padding: 0 8px; height: 20px; line-height: 20px;
  cursor: pointer; font-size: 13px; color: var(--el-text-color-primary);
}
.zoom-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.zoom-btn:hover:not(:disabled) { border-color: var(--el-color-primary); color: var(--el-color-primary); }
.zoom-label { min-width: 40px; text-align: center; font-size: 12px; font-weight: 600; color: var(--el-text-color-primary); }
.fit-btn { font-size: 14px; }

/* 右栏：功能面板 */
.function-panel {
  display: flex; background: var(--el-bg-color);
}

/* 固定切换条 */
.toggle-bar {
  width: 16px; min-width: 16px; cursor: pointer;
  display: flex; align-items: center; justify-content: center;
  background: var(--el-bg-color); border-left: 1px solid var(--el-border-color-light);
  color: var(--el-text-color-disabled); font-size: 10px;
  user-select: none; transition: color 0.15s, background 0.15s;
}
.toggle-bar:hover { background: var(--el-fill-color-light); color: var(--el-color-primary); }

/* 内容面板（滑动） */
.content-panel {
  width: 200px; min-width: 200px;
  overflow: hidden; transition: width 0.25s ease, min-width 0.25s ease;
  border-left: none;
}
.content-panel.collapsed { width: 0; min-width: 0; }

.panel-body { display: flex; flex-direction: column; height: 100%; width: 200px; }

/* 功能按钮 */
.function-buttons {
  padding: 8px; display: flex; flex-wrap: wrap; gap: 4px;
  border-bottom: 1px solid var(--el-border-color-light);
}

.fn-btn {
  font-size: 11px; padding: 4px 8px; border-radius: 4px;
  border: 1px solid var(--el-border-color-light);
  background: transparent; color: var(--el-text-color-regular);
  cursor: pointer; transition: all 0.15s; white-space: nowrap;
}
.fn-btn:hover { border-color: var(--el-color-primary); color: var(--el-color-primary); }
.fn-btn.active { background: var(--el-color-primary); color: #fff; border-color: var(--el-color-primary); }

/* 参数区 */
.params-area { flex: 1; padding: 10px; overflow: auto; }
.param-group { margin-bottom: 10px; }
.param-label { display: block; font-size: 11px; color: var(--el-text-color-secondary); margin-bottom: 4px; }

/* 执行区 */
.exec-area {
  padding: 10px; border-top: 1px solid var(--el-border-color-light);
}
.exec-btn { width: 100%; margin-top: 6px; }
</style>
