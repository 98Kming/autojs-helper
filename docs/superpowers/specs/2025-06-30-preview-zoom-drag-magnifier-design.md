# 预览区图片缩放/拖拽/放大镜功能设计

## 概述

在 ImageModule.vue 的中栏（图片预览区）实现图片的缩放、拖拽平移和放大镜功能。参考 `ai-autojs/py/app/widgets/image_viewer.py` 和 `magnifier_lens.py` 的算法，适配为 Vue 3 + CSS Transform + Canvas 方案。

## 技术方案

CSS Transform（`transform: translate(px, px) scale(n)`）实现缩放和拖拽，Canvas 实现放大镜像素级采样渲染。

### 缩放

- 缩放范围：0.2x ~ 10.0x
- 滚轮缩放因子：1.15（每次滚轮缩放 1.15 倍）
- 按钮缩放步长：0.15（+/- 按钮每次增减 0.15 倍）
- 以鼠标位置为中心缩放（参考 `image_viewer.py:220-245`）：
  1. 缩放前记录鼠标位置的图片像素坐标 oldPixel
  2. 应用新缩放值 newZoom
  3. 重算居中偏移 centerOffset
  4. 调整 panOffset，使 oldPixel 在新缩放下仍对齐鼠标位置

### 拖拽

- 鼠标按下记录起始位置，拖拽更新 panOffset
- 光标：hover 时 `grab`，拖拽时 `grabbing`
- 拖拽偏移在缩放后保留

### 放大镜

- 由复选框 `☐ 放大镜` 开关控制启用
- 启用后鼠标进入图片区域自动显示浮层，移出隐藏
- 浮层位置：光标右下偏移 20px，不遮挡鼠标指向区域
- Canvas 绘制（190×190px 正方形镜片）：
  - 10x 放大，19×19 源像素（奇数，中心像素精确居中）
  - 像素网格线（间距 10px，对应原图 1px）
  - 红色十字准星穿过中心像素
  - 底部 24px 信息栏：坐标 `(x, y)` + 色块 + HEX 颜色值

### 信息栏（预览区底部）

两行紧凑排列：
- **第一行**：`☐ 放大镜` — 原图尺寸 `1920×1080` — 缩放尺寸 `3840×2160`
- **第二行**：缩放控件 `−  100%  +  ⊡`

缩放尺寸实时计算：`Math.round(origW * zoomLevel) × Math.round(origH * zoomLevel)`

### 自适应

- 加载图片时计算 fit 缩放，使图片完整显示在预览区内
- 双击 / `⊡` 按钮重置为 fit 缩放
- 预览区 resize 时重算居中偏移

## 状态管理

现有状态之外，在 `ImageModule.vue` 的 `script setup` 中新增：

```ts
// 图片加载
const loadedImage = ref<HTMLImageElement | null>(null)
const imageNaturalSize = ref({ w: 0, h: 0 })

// 缩放
const zoomLevel = ref(1.0)            // 当前缩放 0.2~10.0
const fitZoom = ref(1.0)              // 适配视图的缩放值
const centerOffset = ref({ x: 0, y: 0 }) // 居中偏移
const panOffset = ref({ x: 0, y: 0 })    // 用户拖拽偏移

// 拖拽
const isDragging = ref(false)
const dragStart = ref({ x: 0, y: 0 })
const dragStartPan = ref({ x: 0, y: 0 })

// 放大镜
const magnifierEnabled = ref(false)
const mouseOnImage = ref(false)
const cursorPixel = ref({ x: 0, y: 0 })
const cursorColor = ref('#000000')
```

## 图片加载

- 点击图片列表条目时加载对应图片到预览区
- 当前 mock 数据不含图片数据源，预览区加载使用 Canvas 生成的彩色占位图（尺寸与 mock 数据的 resolution 一致）来演示交互
- 加载成功后显示：原始尺寸 → 计算 fitZoom → 显示在预览区中央

仅修改一个文件：`frontend/src/components/ImageModule.vue`

不做组件拆分。所有新增逻辑内聚在现有组件中（预览区交互不涉及其他组件）。
