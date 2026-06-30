# 预览区缩放/拖拽/放大镜 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 在 ImageModule.vue 中栏（图片预览区）实现图片的缩放、拖拽平移和放大镜功能

**架构：** CSS Transform（`translate + scale`）管理缩放/拖拽，Canvas 绘制 10x 放大镜浮层。单文件组件内聚所有逻辑。

**技术栈：** Vue 3 (Composition API), Element Plus, CSS Transform, Canvas 2D

**参考实现：** `ai-autojs/py/app/widgets/image_viewer.py:220-245`（缩放算法），`magnifier_lens.py`（放大镜绘制）

---

### Task 1：预览区图片加载与基础容器

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

**说明：** 将当前预览区占位符替换为图片容器，点击左侧图片列表时加载对应图片到预览区。mock 数据扩展为包含图片数据的占位图。

- [ ] **步骤 1：扩展 mock 数据，为每张图片添加占位图生成函数**

在 `script setup` 中，将 `images` 数组改为包含 data URL 占位图的格式。每张图片用 Canvas 生成一个彩色渐变的占位图：

```ts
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
```

- [ ] **步骤 2：添加预览区图片状态和加载逻辑**

```ts
const selectedImage = ref<ImageItem | null>(null)
const previewLoaded = ref(false)

// 监听列表点击
watch(selectedId, (id) => {
  const img = images.find(i => i.id === id)
  if (img) {
    selectedImage.value = img
    previewLoaded.value = true
    // 后续会在这里触发布局/缩放重置
  }
})

// 初始化选中第一张
selectedImage.value = images[0]
previewLoaded.value = true
```

- [ ] **步骤 3：替换模板预览区占位符为图片容器**

```vue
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
    <!-- 放大镜 Canvas（后续实现） -->
    <!-- 信息栏（后续实现） -->
  </div>
</div>
```

同时定义初始样式：

```css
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
  /* transform 在 script 中通过 style 动态绑定 */
}
```

- [ ] **步骤 4：添加 fitZoom 计算和基本居中显示**

首次加载时计算适配缩放值，使图片完整显示在预览区内。使用 `ResizeObserver` 在容器尺寸变化时重算偏移。

```ts
// refs
const previewContainerRef = ref<HTMLDivElement | null>(null)
const previewImgRef = ref<HTMLImageElement | null>(null)

// 状态
const zoomLevel = ref(1)
const fitZoomValue = ref(1)
const centerOffset = ref({ x: 0, y: 0 })
const panOffset = ref({ x: 0, y: 0 })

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

// 重置视图（加载图片或点击 ⊡ 时调用）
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
    resizeObs = new ResizeObserver(() => {
      if (selectedImage.value) {
        // 保持用户拖拽偏移，重算居中
        centerOffset.value = calcCenterOffset(zoomLevel.value)
      }
    })
    resizeObs.observe(previewContainerRef.value)
  }
})
onUnmounted(() => { resizeObs?.disconnect() })
```

- [ ] **步骤 5：适配 dataUrl 在模板中的引用**

更新左侧列表项模板，使得 `resolution` 显示不再从 mock 数据硬编码，而是用 `img.width × img.height`。

```vue
<div class="item-meta">{{ img.width }}×{{ img.height }} · {{ img.time }}</div>
```

---

### Task 2：缩放功能（滚轮 + 按钮）

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

**说明：** 实现以鼠标位置为中心的滚轮缩放，以及底栏按钮的缩放操作。

- [ ] **步骤 1：实现滚轮缩放事件处理**

算法完全参照 `image_viewer.py:220-245`：

```ts
const MIN_ZOOM = 0.2
const MAX_ZOOM = 10.0
const ZOOM_STEP = 1.15

function onWheel(e: WheelEvent) {
  if (!selectedImage.value) return
  const factor = e.deltaY < 0 ? ZOOM_STEP : 1 / ZOOM_STEP
  const newZoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoomLevel.value * factor))
  if (newZoom === zoomLevel.value) return

  // 获取鼠标相对于容器的位置
  const rect = previewContainerRef.value!.getBoundingClientRect()
  const mx = e.clientX - rect.left
  const my = e.clientY - rect.top

  // 计算鼠标位置的图片像素坐标（缩放前）
  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  const pixelX = (mx - tx) / zoomLevel.value
  const pixelY = (my - ty) / zoomLevel.value

  // 应用新缩放
  zoomLevel.value = newZoom
  centerOffset.value = calcCenterOffset(newZoom)

  // 调整 panOffset 使该像素保持在鼠标下
  const newTx = centerOffset.value.x + panOffset.value.x
  const newTy = centerOffset.value.y + panOffset.value.y
  const targetX = mx - pixelX * newZoom
  const targetY = my - pixelY * newZoom
  panOffset.value = {
    x: panOffset.value.x + (targetX - newTx),
    y: panOffset.value.y + (targetY - newTy),
  }
}
```

- [ ] **步骤 2：实现缩放按钮**

在底栏添加缩放控制：

```ts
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

// 以预览区中心为基准应用缩放（按钮调用）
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
```

- [ ] **步骤 3：在模板中添加底栏缩放控件**

```vue
<div class="info-bar">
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
```

样式：

```css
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
```

删除原有的 `.preview-placeholder` 相关样式和 `.zoom-controls` 样式。

---

### Task 3：拖拽平移

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

**说明：** 图片上鼠标按下拖拽平移图片。

- [ ] **步骤 1：添加拖拽事件处理**

```ts
const isDragging = ref(false)
const dragStartPos = ref({ x: 0, y: 0 })
const dragStartPan = ref({ x: 0, y: 0 })

function onMouseDown(e: MouseEvent) {
  // 仅左键拖拽，不干扰放大镜
  if (e.button !== 0 || magnifierEnabled.value) return
  isDragging.value = true
  dragStartPos.value = { x: e.clientX, y: e.clientY }
  dragStartPan.value = { ...panOffset.value }
  const img = previewImgRef.value
  if (img) img.style.cursor = 'grabbing'
}

function onMouseMove(e: MouseEvent) {
  if (isDragging.value) {
    const dx = e.clientX - dragStartPos.value.x
    const dy = e.clientY - dragStartPos.value.y
    panOffset.value = {
      x: dragStartPan.value.x + dx,
      y: dragStartPan.value.y + dy,
    }
    return
  }
  // 放大镜的鼠标追踪在后续任务实现
}

function onMouseUp(e: MouseEvent) {
  if (e.button !== 0) return
  isDragging.value = false
  const img = previewImgRef.value
  if (img) img.style.cursor = 'grab'
}

function onMouseLeave() {
  isDragging.value = false
  const img = previewImgRef.value
  if (img) img.style.cursor = ''
  mouseOnImage.value = false // 用于放大镜
}
```

- [ ] **步骤 2：添加滚动边界保护（防止拖拽到视野外太远）**

拖拽不设硬边界（用户需要自由拖拽到图片边缘外查看细节）。与参考代码行为一致。

---

### Task 4：放大镜功能

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

**说明：** 通过 checkbox 开关控制，启用后鼠标进入图片区域显示 10x 放大镜浮层。

- [ ] **步骤 1：添加放大镜状态和 Canvas 引用**

```ts
const magnifierEnabled = ref(false)
const mouseOnImage = ref(false)
const cursorPixel = ref({ x: 0, y: 0 })
const cursorColor = ref('#000000')
const magnifierCanvasRef = ref<HTMLCanvasElement | null>(null)
const sourceCanvasRef = ref<HTMLCanvasElement | null>(null) // 隐藏源图 Canvas
```

- [ ] **步骤 2：加载图片时构建源图 Canvas**

扩展图片加载逻辑，将图片绘制到隐藏的 offscreen canvas 供放大镜采样：

```ts
// 扩展 resetView / loadImage 逻辑
let sourceCanvas: HTMLCanvasElement | null = null

watch(selectedImage, () => {
  nextTick(() => {
    resetView()
    buildSourceCanvas()
  })
})

function buildSourceCanvas() {
  if (!selectedImage.value) return
  const img = new Image()
  img.onload = () => {
    sourceCanvas = document.createElement('canvas')
    sourceCanvas.width = img.width
    sourceCanvas.height = img.height
    const ctx = sourceCanvas.getContext('2d')!
    ctx.drawImage(img, 0, 0)
  }
  img.src = selectedImage.value.dataUrl
}
```

- [ ] **步骤 3：在模板中添加放大镜 Canvas 覆盖层**

```vue
<canvas v-show="magnifierEnabled && mouseOnImage"
  ref="magnifierCanvasRef"
  class="magnifier-canvas"
  :width="MAGNIFIER_SIZE"
  :height="MAGNIFIER_SIZE + 24"
  style="position: fixed; pointer-events: none; z-index: 1000;
    border: 2px solid rgba(255,255,255,0.8);
    border-radius: 4px; box-shadow: 0 2px 12px rgba(0,0,0,0.3);" />
```

- [ ] **步骤 4：在 mouseMove 中追踪像素坐标并绘制放大镜**

```ts
const MAGNIFIER_SIZE = 190
const MAGNIFIER_ZOOM = 10
const MAGNIFIER_OFFSET = 20 // 光标右下偏移

function onMouseMove(e: MouseEvent) {
  // ... 拖拽逻辑

  // 放大镜追踪
  if (magnifierEnabled.value && selectedImage.value && sourceCanvas) {
    const rect = previewContainerRef.value!.getBoundingClientRect()
    const mx = e.clientX - rect.left
    const my = e.clientY - rect.top
    const tx = centerOffset.value.x + panOffset.value.x
    const ty = centerOffset.value.y + panOffset.value.y
    const px = Math.round((mx - tx) / zoomLevel.value)
    const py = Math.round((my - ty) / zoomLevel.value)

    if (px >= 0 && px < selectedImage.value.width && py >= 0 && py < selectedImage.value.height) {
      cursorPixel.value = { x: px, y: py }
      mouseOnImage.value = true

      // 采样颜色
      const srcCtx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
      const [r, g, b] = srcCtx.getImageData(px, py, 1, 1).data
      cursorColor.value = `#${r.toString(16).padStart(2,'0')}${g.toString(16).padStart(2,'0')}${b.toString(16).padStart(2,'0')}`.toUpperCase()

      // 更新 Canvas 位置
      const canvas = magnifierCanvasRef.value!
      canvas.style.left = `${e.clientX + MAGNIFIER_OFFSET}px`
      canvas.style.top = `${e.clientY + MAGNIFIER_OFFSET}px`

      // 绘制放大镜
      drawMagnifier(px, py)
    } else {
      mouseOnImage.value = false
    }
  } else {
    mouseOnImage.value = false
  }
}

function drawMagnifier(px: number, py: number) {
  const canvas = magnifierCanvasRef.value!
  if (!canvas) return
  const ctx = canvas.getContext('2d')!
  const halfSource = MAGNIFIER_SIZE / (2 * MAGNIFIER_ZOOM) // 9

  // 清空
  ctx.clearRect(0, 0, canvas.width, canvas.height)

  // 1. 绘制 19×19 源像素 → 10x → 190×190
  const srcX = px - halfSource // 9
  const srcY = py - halfSource
  ctx.imageSmoothingEnabled = false
  ctx.drawImage(
    sourceCanvas!,
    srcX, srcY, halfSource * 2 + 1, halfSource * 2 + 1,
    0, 0, MAGNIFIER_SIZE, MAGNIFIER_SIZE
  )

  // 2. 像素网格
  ctx.strokeStyle = 'rgba(128, 128, 128, 0.3)'
  ctx.lineWidth = 1
  for (let i = 0; i <= MAGNIFIER_SIZE; i += MAGNIFIER_ZOOM) {
    ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i, MAGNIFIER_SIZE); ctx.stroke()
    ctx.beginPath(); ctx.moveTo(0, i); ctx.lineTo(MAGNIFIER_SIZE, i); ctx.stroke()
  }

  // 3. 红色十字准星
  const cx = MAGNIFIER_SIZE / 2
  const cy = MAGNIFIER_SIZE / 2
  ctx.strokeStyle = 'rgba(255, 50, 50, 0.8)'
  ctx.lineWidth = 2
  ctx.beginPath(); ctx.moveTo(cx, 0); ctx.lineTo(cx, MAGNIFIER_SIZE); ctx.stroke()
  ctx.beginPath(); ctx.moveTo(0, cy); ctx.lineTo(MAGNIFIER_SIZE, cy); ctx.stroke()

  // 4. 边框（由 CSS 完成，但加一条内发光白边）
  ctx.strokeStyle = 'rgba(255,255,255,0.5)'
  ctx.lineWidth = 1
  ctx.strokeRect(0, 0, MAGNIFIER_SIZE, MAGNIFIER_SIZE)

  // 5. 底部信息栏
  const infoY = MAGNIFIER_SIZE
  ctx.fillStyle = 'rgba(0,0,0,0.8)'
  ctx.fillRect(0, infoY, MAGNIFIER_SIZE, 24)

  ctx.font = '10px Consolas, monospace'
  ctx.textBaseline = 'middle'
  ctx.fillStyle = 'white'
  ctx.fillText(`(${px}, ${py})`, 4, infoY + 12)

  // 色块
  ctx.fillStyle = cursorColor.value
  ctx.fillRect(MAGNIFIER_SIZE - 62, infoY + 4, 16, 16)
  ctx.strokeStyle = 'rgba(255,255,255,0.5)'
  ctx.lineWidth = 1
  ctx.strokeRect(MAGNIFIER_SIZE - 62, infoY + 4, 16, 16)

  ctx.fillStyle = 'white'
  ctx.fillText(cursorColor.value, MAGNIFIER_SIZE - 42, infoY + 12)
}
```

- [ ] **步骤 5：鼠标离开图片时隐藏放大镜**

已在 `onMouseMove` 中处理（设置 `mouseOnImage = false`）+ `onMouseLeave` 中处理。

---

### Task 5：清理旧代码与最终验证

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：删除不再使用的旧代码**

从模板中删除：旧的 `.preview-placeholder` → 替换为 `v-if="!selectedImage"` 的简版占位符
从样式中删除：`.preview-placeholder`、旧 `.zoom-controls`、`.zoom-btn`（已被新的 info-bar 替代）
从 script 中删除：旧的硬编码 `placeholder` 模板字符串

- [ ] **步骤 2：验证编译和交互检查**

```bash
cd frontend && npx vue-tsc --noEmit && npx vite build
```

确认无 TS 错误且构建成功。

- [ ] **步骤 3：启动开发服务器手动验证**

```bash
cd frontend && npx vite
```

验证检查清单：
- [ ] 点击左侧图片列表项 → 预览区显示对应彩色占位图
- [ ] 滚轮缩放 → 以鼠标位置为中心缩放
- [ ] 缩放按钮 `+/−` → 以预览区中心为基准缩放
- [ ] 缩放范围锁定在 0.2x~10x
- [ ] 拖拽平移 → 图片跟随鼠标移动
- [ ] 双击/⊡ 按钮 → 重置为适配视图
- [ ] 勾选放大镜 → 鼠标进图片区显示 Canvas 浮层
- [ ] 放大镜显示像素网格、十字准星、坐标和色值
- [ ] 取消放大镜 → 不再显示浮层
- [ ] 信息栏显示正确的原图和缩放后尺寸
- [ ] 窗口缩放 → 图片重新居中

- [ ] **步骤 4：Commit**

```bash
git add frontend/src/components/ImageModule.vue docs/superpowers/specs/2025-06-30-preview-zoom-drag-magnifier-design.md
git commit -m "feat: 预览区图片缩放/拖拽/放大镜功能"
```
