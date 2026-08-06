# 二值化实时预览设计规格

## 概述

二值化（`images.inRange` 颜色范围过滤）功能增加实时预览：调整颜色下界/上界（el-color-picker 选色或点击图片吸取）时，预览区实时显示二值化结果。「执行」按钮保留（调后端生成并保存图片）。

## 方案

**overlay canvas 前端逐像素处理（方案 A，已批准）：**

- binary 模式下在预览区叠加一个 canvas（transform 与 img 同步），把原图 ImageData 逐像素做闭区间范围判断后 `putImageData` 显示
- 像素判断逻辑与后端 `cv2.inRange` 等价（逐通道 `[lower, upper]` 闭区间比较），预览与执行结果一致
- 原图显示语义不变：放大镜、吸取取色继续读原图 `sourceCanvas`（黑白预览图中看不出颜色，选色需要看原图）
- 与 crop overlay 同架构，复用现有模式

性能预估：1080×2400 图一次处理约 20-40ms，颜色变化频率低（选色器选完 / 吸取一次），无需防抖；若实测 el-color-picker 拖动卡顿，再加 200ms 防抖（作为实现后验证项）。

## 修改清单

### 1. frontend/src/components/ImageModule.vue — 预览 canvas

**模板**（`<img>` 之后、放大镜 canvas 之前新增）：

```html
<canvas v-if="activeFn === 'binary' && selectedImage"
  ref="binaryPreviewCanvasRef"
  class="binary-preview"
  :style="imgStyle" />
```

**CSS**（`.crop-overlay` 样式附近新增）：

```css
.binary-preview {
  position: absolute; top: 0; left: 0;
  pointer-events: none; z-index: 4;
}
```

- `:style="imgStyle"` 直接复用原图的 transform（translate + scale），缩放/平移时预览跟随
- `pointer-events: none` 让鼠标事件穿透到 img（吸取点击、拖拽平移、滚轮缩放不受影响）
- z-index 4：在 img 之上、crop-overlay（5）之下（binary 与 crop/ocr 模式互斥，实际不会同屏）

**新增函数：**

```ts
// 解析 "#RRGGBB" → { r, g, b }；无效返回 null（前端 RGB 顺序，getImageData 为 RGBA）
function parseHex(hex: string): { r: number; g: number; b: number } | null

// 纯函数：对 ImageData.data 逐像素做闭区间范围判断，范围内 → 255，范围外 → 0（alpha 保持）
function applyInRangeToPixelData(data: Uint8ClampedArray,
                                  lower: { r: number; g: number; b: number },
                                  upper: { r: number; g: number; b: number }): void

// canvas 操作：读 sourceCanvas → applyInRangeToPixelData → putImageData 到预览 canvas
function applyBinaryPreview(): void
```

`applyBinaryPreview` 流程：
1. `activeFn !== 'binary'` 或 `!sourceCanvas` → 直接 return
2. 解析 `params.binary.lower` / `upper`，任一解析失败 → return（el-color-picker 保证合法，防御 API 状态异常）
3. canvas.width/height = sourceCanvas 尺寸（transform 已由 imgStyle 同步，无需处理缩放）
4. `srcCtx.getImageData(0, 0, w, h)` → `applyInRangeToPixelData` → `putImageData`
5. 用 try/catch 包裹 getImageData/putImageData：jsdom 测试环境不支持 getImageData 会抛错，真实环境正常；核心逻辑在纯函数中独立测试，不依赖 canvas

**触发时机：**

- `watch([params.binary.lower, params.binary.upper])` → 重算（选色器选完、吸取填色后自动触发）
- `watch(activeFn)`：进入 binary → `nextTick(applyBinaryPreview)`；离开 binary → 清空预览（`canvas.width = 0`）
- `loadImageData` 的 onload 回调（sourceCanvas 就绪处）：`if (activeFn.value === 'binary') applyBinaryPreview()`（切图时 sourceCanvas 重建后重算）

### 2. 执行与交互（不变）

- 「执行」按钮：调 `api.in_range_image` 生成保存，与预览共用同一参数，结果一致
- 吸取交互（startPickColor/pickColorForBinary）：填色后经 watch 自动触发预览重算，无需改动

### 3. 测试 — frontend/src/components/ImageModule.test.ts

**纯函数测试（jsdom 可测，不依赖 canvas）：**

- `applyInRangeToPixelData`：
  - 全范围（#000000~#ffffff）→ 所有像素变 255
  - 精确范围（#ff0000~#ff0000）→ 红色像素 255、其他像素 0
  - 范围外颜色 → 全 0
  - alpha 通道保持 255
- `parseHex`：合法值解析正确（#FF0000 → {r:255,g:0,b:0}）、非法值（长度错误/非法字符/缺 #）返回 null

**组件测试：**

- 进入二值化模式 → `.binary-preview` canvas 存在且可见
- 离开二值化模式 → canvas 消失
- 二值化模式下执行按钮仍可调 `in_range_image`（沿用现有透传测试）

## 边界情况

- **jsdom 不支持 getImageData**：`applyBinaryPreview` 用 try/catch 包裹（测试环境静默跳过），核心逻辑提取纯函数独立测试
- **大图性能**：一次处理约 20-40ms（1080×2400）；实测 el-color-picker 拖动若卡顿，加 200ms 防抖
- **放大镜**：读 sourceCanvas 原图，预览模式下显示原图局部（辅助选色），行为不变
- **切图/切功能**：activeFn watch 清空预览；onload 回调在 sourceCanvas 重建后重算
- **预览与执行一致性**：前端逐通道闭区间比较与后端 cv2.inRange 语义等价
