# 阈值化/自适应阈值化实时预览实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 阈值化（7 种类型含 Otsu/Triangle）与自适应阈值化（MEAN_C/GAUSSIAN_C）获得实时预览，「按住看原图」按钮与空格快捷键同步扩展，预览与 cv2 执行结果一致。

**架构：** 新增纯函数文件 `frontend/src/utils/imageThreshold.ts`（无 DOM 依赖，可单测）：7 种阈值类型变换、灰度直方图、Otsu/Triangle 自动阈值、自适应阈值（积分图/可分离高斯）。ImageModule.vue 中 `applyBinaryPreview` 重构为 `applyPreview` 按 activeFn 分发，overlay v-if、「原图」按钮 v-if、空格快捷键 activeFn 条件从 binary/interval 扩展为 4 个功能，自适应邻域统计图按 method/block 缓存。

**技术栈：** Vue 3（script setup）、Vitest + jsdom

**规格：** [2026-08-14-threshold-adaptive-preview-design.md](../specs/2026-08-14-threshold-adaptive-preview-design.md)

---

## 文件结构

- 创建：`frontend/src/utils/imageThreshold.ts` — 阈值化/自适应阈值化像素变换纯函数
- 创建：`frontend/src/utils/imageThreshold.test.ts` — 纯函数单测（7 类型 + Otsu + Triangle + 自适应）
- 修改：`frontend/src/components/ImageModule.vue` — applyPreview 统一分发、模板/快捷键条件扩展、自适应缓存
- 修改：`frontend/src/components/ImageModule.test.ts` — 新用例 + **更新现有「离开二值化模式隐藏预览 canvas」用例**（它点「阈值化」离开，阈值化有预览后会挂，需改点「灰度化」）

## 关键现有代码位置

- 像素工具函数先例：`frontend/src/utils/imageRange.ts`（parseHex/applyInRangeToPixelData/intervalToRange），单测在 `imageRange.test.ts`
- 预览 overlay canvas 模板：`ImageModule.vue:73-76`（v-if `activeFn === 'binary' || 'interval'`）
- 「原图」按钮：`ImageModule.vue:101-106`（v-if 同）
- `applyBinaryPreview`/`clearBinaryPreview`：`ImageModule.vue:1687-1723`
- 参数 watch：`ImageModule.vue:1122-1127`
- activeFn watch（切换功能清预览）：`ImageModule.vue:1114-1119`（`if (fn === 'binary' || fn === 'interval') nextTick(applyBinaryPreview) else clearBinaryPreview()`）
- 空格快捷键 `onKeyDown`：`ImageModule.vue:1699-1706`（activeFn 检查在 1701 行）
- 现有测试「离开二值化模式隐藏预览 canvas」：`ImageModule.test.ts:439-445`（离开时点「阈值化」按钮）

---

### 任务 1：阈值化 7 类型纯函数（TDD）

**文件：**
- 创建：`frontend/src/utils/imageThreshold.ts`
- 测试：`frontend/src/utils/imageThreshold.test.ts`

- [ ] **步骤 1：编写失败的测试**

创建 `frontend/src/utils/imageThreshold.test.ts`：

```ts
import { describe, it, expect } from 'vitest'
import {
  grayValue, applyThresholdToPixelData, computeGrayHistogram,
  computeOtsuThreshold, computeTriangleThreshold,
} from './imageThreshold'

function makePixelData(...pixels: [number, number, number][]): Uint8ClampedArray {
  const data = new Uint8ClampedArray(pixels.length * 4)
  pixels.forEach(([r, g, b], i) => {
    data[i * 4] = r
    data[i * 4 + 1] = g
    data[i * 4 + 2] = b
    data[i * 4 + 3] = 255
  })
  return data
}

function grayOf(data: Uint8ClampedArray): number[] {
  const out: number[] = []
  for (let i = 0; i < data.length; i += 4) out.push(data[i])
  return out
}

describe('grayValue', () => {
  it('BT.601 灰度：0.299r + 0.587g + 0.114b，round 取整', () => {
    expect(grayValue(255, 0, 0)).toBe(Math.round(0.299 * 255))   // 76
    expect(grayValue(0, 255, 0)).toBe(Math.round(0.587 * 255))   // 150
    expect(grayValue(0, 0, 255)).toBe(Math.round(0.114 * 255))   // 29
    expect(grayValue(255, 255, 255)).toBe(255)
    expect(grayValue(0, 0, 0)).toBe(0)
  })
})

describe('applyThresholdToPixelData - binary/binary_inv', () => {
  // 灰度值：10, 20, 30
  it('binary: src > thresh ? maxval : 0（严格大于，=thresh 归 0）', () => {
    const data = makePixelData([0, 0, 10], [0, 0, 20], [0, 0, 30])
    applyThresholdToPixelData(data, 'binary', 20, 255)
    expect(grayOf(data)).toEqual([0, 0, 255])
  })

  it('binary_inv: src > thresh ? 0 : maxval', () => {
    const data = makePixelData([0, 0, 10], [0, 0, 20], [0, 0, 30])
    applyThresholdToPixelData(data, 'binary_inv', 20, 255)
    expect(grayOf(data)).toEqual([255, 255, 0])
  })
})

describe('applyThresholdToPixelData - trunc/tozero/tozero_inv', () => {
  it('trunc: min(src, thresh)，maxval 忽略', () => {
    const data = makePixelData([0, 0, 10], [0, 0, 128], [0, 0, 200])
    applyThresholdToPixelData(data, 'trunc', 100, 999)
    expect(grayOf(data)).toEqual([10, 100, 100])
  })

  it('tozero: src > thresh ? src : 0', () => {
    const data = makePixelData([0, 0, 10], [0, 0, 128], [0, 0, 200])
    applyThresholdToPixelData(data, 'tozero', 100, 999)
    expect(grayOf(data)).toEqual([0, 128, 200])
  })

  it('tozero_inv: src > thresh ? 0 : src', () => {
    const data = makePixelData([0, 0, 10], [0, 0, 128], [0, 0, 200])
    applyThresholdToPixelData(data, 'tozero_inv', 100, 999)
    expect(grayOf(data)).toEqual([10, 0, 0])
  })
})

describe('computeGrayHistogram / Otsu / Triangle', () => {
  it('直方图统计 256 级灰度', () => {
    const data = makePixelData([0, 0, 10], [0, 0, 10], [0, 0, 200])
    const hist = computeGrayHistogram(data)
    expect(hist[10]).toBe(2)
    expect(hist[200]).toBe(1)
    expect(hist.reduce((a, b) => a + b, 0)).toBe(3)
  })

  it('Otsu：双峰直方图阈值落在两簇之间', () => {
    const hist = new Array(256).fill(0)
    for (let i = 0; i <= 99; i++) hist[i] = 1    // 低簇
    for (let i = 200; i <= 255; i++) hist[i] = 1  // 高簇
    const t = computeOtsuThreshold(hist)
    expect(t).toBeGreaterThanOrEqual(99)
    expect(t).toBeLessThanOrEqual(200)
  })

  it('Otsu：平局取最小阈值', () => {
    // 全部像素同灰度 → 任何阈值类间方差为 0，取遍历第一个（最小 t）
    const hist = new Array(256).fill(0)
    hist[128] = 10
    expect(computeOtsuThreshold(hist)).toBe(0)
  })

  it('Triangle：单峰右偏直方图阈值在峰右侧', () => {
    const hist = new Array(256).fill(0)
    for (let i = 0; i <= 100; i++) hist[i] = i + 1   // 0..100 递增，峰值 100
    for (let i = 101; i <= 200; i++) hist[i] = 201 - i // 101..200 递减到 1
    const t = computeTriangleThreshold(hist)
    expect(t).toBeGreaterThan(50)
    expect(t).toBeLessThan(150)
  })

  it('otsu 类型应用自动阈值 + binary 语义', () => {
    const data = makePixelData([0, 0, 10], [0, 0, 10], [0, 0, 200])
    applyThresholdToPixelData(data, 'otsu', 0, 255)
    const out = grayOf(data)
    expect(out[0]).toBe(0)
    expect(out[2]).toBe(255)
  })

  it('triangle 类型应用自动阈值 + binary 语义', () => {
    const data = makePixelData([0, 0, 10], [0, 0, 10], [0, 0, 200])
    applyThresholdToPixelData(data, 'triangle', 0, 255)
    const out = grayOf(data)
    // 阈值应介于 10 与 200 之间（两簇分离）
    expect(out[0]).toBe(0)
    expect(out[2]).toBe(255)
  })
})
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/utils/imageThreshold.test.ts`
预期：FAIL，报错 "Cannot find module './imageThreshold'"

- [ ] **步骤 3：编写最少实现**

创建 `frontend/src/utils/imageThreshold.ts`：

```ts
// 阈值化/自适应阈值化实时预览的像素处理纯函数
// 与后端 cv2.threshold / cv2.adaptiveThreshold 语义一致（灰度转换 BT.601，比较严格大于）

export function grayValue(r: number, g: number, b: number): number {
  return Math.round(0.299 * r + 0.587 * g + 0.114 * b)
}

// 就地修改 ImageData.data：RGBA → 灰度结果（RGB 同值，alpha 255）
export function applyThresholdToPixelData(
  data: Uint8ClampedArray,
  type: string,
  thresh: number,
  maxval: number,
): void {
  // Otsu/Triangle 自动阈值：先从原数据统计直方图
  let autoT: number | null = null
  if (type === 'otsu' || type === 'triangle') {
    const hist = new Array(256).fill(0)
    for (let i = 0; i < data.length; i += 4) {
      hist[grayValue(data[i], data[i + 1], data[i + 2])]++
    }
    autoT = type === 'otsu' ? computeOtsuThreshold(hist) : computeTriangleThreshold(hist)
  }
  const t = autoT ?? thresh
  for (let i = 0; i < data.length; i += 4) {
    const src = grayValue(data[i], data[i + 1], data[i + 2])
    let v: number
    switch (type) {
      case 'binary': v = src > t ? maxval : 0; break
      case 'binary_inv': v = src > t ? 0 : maxval; break
      case 'trunc': v = Math.min(src, t); break
      case 'tozero': v = src > t ? src : 0; break
      case 'tozero_inv': v = src > t ? 0 : src; break
      case 'otsu':
      case 'triangle': v = src > t ? maxval : 0; break
      default: v = 0
    }
    data[i] = v
    data[i + 1] = v
    data[i + 2] = v
    data[i + 3] = 255
  }
}

export function computeGrayHistogram(data: Uint8ClampedArray): number[] {
  const hist = new Array(256).fill(0)
  for (let i = 0; i < data.length; i += 4) {
    hist[grayValue(data[i], data[i + 1], data[i + 2])]++
  }
  return hist
}

// Otsu 最大类间方差法；平局取最小阈值（与 OpenCV 遍历方向一致）
export function computeOtsuThreshold(hist: number[]): number {
  const total = hist.reduce((a, b) => a + b, 0)
  const totalSum = hist.reduce((s, n, i) => s + n * i, 0)
  let sumB = 0
  let wB = 0
  let best = 0
  let bestVar = -1
  for (let t = 0; t < 256; t++) {
    wB += hist[t]
    if (wB === 0) continue
    const wF = total - wB
    if (wF === 0) break
    sumB += t * hist[t]
    const mB = sumB / wB
    const mF = (totalSum - sumB) / wF
    const between = wB * wF * (mB - mF) * (mB - mF)
    if (between > bestVar) {
      bestVar = between
      best = t
    }
  }
  return best
}

// Triangle 三角法（照 OpenCV thresh.cpp 语义）
export function computeTriangleThreshold(hist: number[]): number {
  let maxpos = 0
  for (let i = 1; i < 256; i++) {
    if (hist[i] > hist[maxpos]) maxpos = i
  }
  let minpos = 0
  if (maxpos > 127) {
    for (let i = 0; i < 256; i++) { if (hist[i] > 0) { minpos = i; break } }
  } else {
    for (let i = 255; i >= 0; i--) { if (hist[i] > 0) { minpos = i; break } }
  }
  if (minpos === maxpos) return maxpos
  const x1 = minpos, y1 = hist[minpos]
  const x2 = maxpos, y2 = hist[maxpos]
  // 遍历其间 bin，找与 (x1,y1)-(x2,y2) 连线垂直距离最大的点
  let best = minpos
  let bestDist = -1
  const dx = x2 - x1
  const dy = y2 - y1
  const len = Math.sqrt(dx * dx + dy * dy)
  for (let x = minpos; x <= maxpos; x++) {
    const y = hist[x]
    const dist = Math.abs((dy * x - dx * y + x2 * y1 - y2 * x1) / len)
    if (dist > bestDist) {
      bestDist = dist
      best = x
    }
  }
  return best
}
```

- [ ] **步骤 4：运行测试验证通过**

运行：`cd frontend && npx vitest run src/utils/imageThreshold.test.ts`
预期：PASS（全部用例）

- [ ] **步骤 5：Commit**

```bash
git add frontend/src/utils/imageThreshold.ts frontend/src/utils/imageThreshold.test.ts
git commit -m "feat: 阈值化 7 类型实时预览纯函数（含 Otsu/Triangle 自动阈值）"
```

### 任务 2：自适应阈值化纯函数（TDD）

**文件：**
- 修改：`frontend/src/utils/imageThreshold.ts`
- 测试：`frontend/src/utils/imageThreshold.test.ts`

- [ ] **步骤 1：追加失败的测试**

在 `imageThreshold.test.ts` 末尾追加（**import 放文件顶部现有 import 行后，不要写在文件中间**）：

```ts
describe('applyAdaptiveThresholdToPixelData - MEAN_C', () => {
  // 3×3 灰度（RGB 同值）：
  // [10, 20, 30]
  // [40, 50, 60]
  // [70, 80, 90]
  const pixels: [number, number, number][] = [
    [10, 10, 10], [20, 20, 20], [30, 30, 30],
    [40, 40, 40], [50, 50, 50], [60, 60, 60],
    [70, 70, 70], [80, 80, 80], [90, 90, 90],
  ]

  it('block=3、C=0：中心 50 的邻域均值为 50，50 > 50 为假 → 0', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary', 255, 3, 0)
    expect(grayOf(data)).toEqual([
      0, 0, 0,
      0, 0, 0,
      0, 0, 0,
    ])
  })

  it('block=3、C=1：中心 50 与邻域均值 50 比较 50 > 49 为真 → 255', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary', 255, 3, 1)
    expect(grayOf(data)).toEqual([
      0, 0, 0,
      0, 255, 0,
      0, 0, 0,
    ])
  })

  it('边界像素按 replicate 处理（clamp 到图像边缘）', () => {
    // 左上角 (0,0) 灰度 10：block=3 窗口（replicate）=[10,10,20; 10,10,20; 40,40,50]
    // 均值 = (10*4 + 20*2 + 40*2 + 50) / 9 = 210/9 ≈ 23.33，10 > 23.33 → 0
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary', 255, 3, 0)
    expect(grayOf(data)[0]).toBe(0)
  })

  it('binary_inv 取反语义', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary_inv', 255, 3, 1)
    // 中心 50 > 49 为真 → binary_inv 输出 0；其余输出 255
    expect(grayOf(data)[4]).toBe(0)
    expect(grayOf(data)[0]).toBe(255)
  })
})

describe('applyAdaptiveThresholdToPixelData - GAUSSIAN_C', () => {
  const pixels: [number, number, number][] = [
    [10, 10, 10], [20, 20, 20], [30, 30, 30],
    [40, 40, 40], [50, 50, 50], [60, 60, 60],
    [70, 70, 70], [80, 80, 80], [90, 90, 90],
  ]

  it('block=3：3×3 高斯核（sigma=0.8）卷积中心 ≈ 50，C=0 比较 50>50 为假 → 0', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'gaussian_c', 'binary', 255, 3, 0)
    expect(grayOf(data)[4]).toBe(0)
  })

  it('block=3、C=1：中心加权均值≈50 > 49 为真 → 255', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'gaussian_c', 'binary', 255, 3, 1)
    expect(grayOf(data)[4]).toBe(255)
  })

  it('边界像素按 replicate 处理', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'gaussian_c', 'binary', 255, 3, 0)
    // 角点加权均值 > 10（邻域含更大值），10 > mean 为假 → 0
    expect(grayOf(data)[0]).toBe(0)
  })
})
```

注意：原文件顶部的 `makePixelData`/`grayOf` 辅助函数定义在第一个 describe 之前，本段直接复用；文件顶部 import 行更新为：

```ts
import {
  grayValue, applyThresholdToPixelData, computeGrayHistogram,
  computeOtsuThreshold, computeTriangleThreshold, applyAdaptiveThresholdToPixelData,
} from './imageThreshold'
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/utils/imageThreshold.test.ts`
预期：FAIL，`applyAdaptiveThresholdToPixelData is not a function`

- [ ] **步骤 3：追加最少实现**

在 `imageThreshold.ts` 末尾追加（最终版本，无占位）：

```ts
// 自适应阈值：邻域统计（均值/高斯加权均值）与比较分离。
// 积分图（MEAN_C）/可分离卷积（GAUSSIAN_C）均只依赖 method+block，
// 由调用方缓存（见 ImageModule 的 adaptiveStatsCache）。

// 生成归一化一维高斯核（OpenCV getGaussianKernel 默认 sigma 公式）
function gaussianKernel1D(block: number): number[] {
  const sigma = ((block - 1) * 0.5 - 1) * 0.3 + 0.8
  const center = (block - 1) / 2
  const kernel: number[] = []
  let sum = 0
  for (let i = 0; i < block; i++) {
    const d = i - center
    const w = Math.exp(-(d * d) / (2 * sigma * sigma))
    kernel.push(w)
    sum += w
  }
  for (let i = 0; i < block; i++) kernel[i] /= sum
  return kernel
}

// 计算邻域统计图（宽度 w、高度 h 的灰度），返回 Float32Array（行优先）
export function computeAdaptiveMeans(
  gray: Uint8Array,
  w: number,
  h: number,
  method: string,
  block: number,
): Float32Array {
  const means = new Float32Array(w * h)
  if (method === 'mean_c') {
    // 积分图（尺寸 (w+1)×(h+1)）
    const integral = new Float64Array((w + 1) * (h + 1))
    for (let y = 0; y < h; y++) {
      let rowSum = 0
      for (let x = 0; x < w; x++) {
        rowSum += gray[y * w + x]
        integral[(y + 1) * (w + 1) + x + 1] = integral[y * (w + 1) + x + 1] + rowSum
      }
    }
    const half = (block - 1) / 2
    for (let y = 0; y < h; y++) {
      const y1 = Math.max(0, y - Math.floor(half))
      const y2 = Math.min(h, y + Math.ceil(half))
      for (let x = 0; x < w; x++) {
        const x1 = Math.max(0, x - Math.floor(half))
        const x2 = Math.min(w, x + Math.ceil(half))
        const area = (x2 - x1) * (y2 - y1)
        const sum = integral[y2 * (w + 1) + x2] - integral[y1 * (w + 1) + x2]
          - integral[y2 * (w + 1) + x1] + integral[y1 * (w + 1) + x1]
        means[y * w + x] = sum / area
      }
    }
  } else {
    // gaussian_c：可分离卷积（水平 + 垂直），边界 replicate（clamp）
    const kernel = gaussianKernel1D(block)
    const half = (block - 1) / 2
    const tmp = new Float64Array(w * h)
    // 水平
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let acc = 0
        for (let k = 0; k < block; k++) {
          const sx = Math.max(0, Math.min(w - 1, x - half + k))
          acc += gray[y * w + sx] * kernel[k]
        }
        tmp[y * w + x] = acc
      }
    }
    // 垂直
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let acc = 0
        for (let k = 0; k < block; k++) {
          const sy = Math.max(0, Math.min(h - 1, y - half + k))
          acc += tmp[sy * w + x] * kernel[k]
        }
        means[y * w + x] = acc
      }
    }
  }
  return means
}

function toGray(data: Uint8ClampedArray): Uint8Array {
  const gray = new Uint8Array(data.length / 4)
  for (let i = 0, j = 0; i < data.length; i += 4, j++) {
    gray[j] = grayValue(data[i], data[i + 1], data[i + 2])
  }
  return gray
}

// 就地修改 ImageData.data：自适应阈值比较（严格大于）。
// means 为邻域统计图缓存（未传时内部现算）；w/h 为图片尺寸
export function applyAdaptiveThresholdToPixelData(
  data: Uint8ClampedArray,
  method: string,
  type: string,
  maxval: number,
  block: number,
  c: number,
  w: number,
  h: number,
  means?: Float32Array,
): void {
  const stats = means ?? computeAdaptiveMeans(toGray(data), w, h, method, block)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4
      const src = grayValue(data[i], data[i + 1], data[i + 2])
      const hit = src > stats[y * w + x] - c
      const v = type === 'binary' ? (hit ? maxval : 0) : (hit ? 0 : maxval)
      data[i] = v
      data[i + 1] = v
      data[i + 2] = v
      data[i + 3] = 255
    }
  }
}
```

- [ ] **步骤 4：更新测试调用签名并验证通过**

测试中 `applyAdaptiveThresholdToPixelData` 的调用需带 `w=3, h=3`：

```ts
applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary', 255, 3, 0, 3, 3)
```

将步骤 1 测试代码里的调用全部改为带 `3, 3` 的签名。

运行：`cd frontend && npx vitest run src/utils/imageThreshold.test.ts`
预期：PASS（全部用例，含任务 1 的）

- [ ] **步骤 5：Commit**

```bash
git add frontend/src/utils/imageThreshold.ts frontend/src/utils/imageThreshold.test.ts
git commit -m "feat: 自适应阈值化实时预览纯函数（积分图 MEAN_C / 可分离高斯 GAUSSIAN_C）"
```

### 任务 3：组件集成（TDD）

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`
- 测试：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：更新现有测试并追加新用例**

在 `ImageModule.test.ts` 中：

**1a. 更新「离开二值化模式隐藏预览 canvas」**（约 439-445 行）：把离开按钮从「阈值化」改为「灰度化」：

```ts
  it('离开二值化模式隐藏预览 canvas', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick()
    expect(wrapper.find('.binary-preview').exists()).toBe(true)

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('灰度化'))!.trigger('click')
    await nextTick()
    await nextTick()
    expect(wrapper.find('.binary-preview').exists()).toBe(false)
  })
```

**1b. 在「按住看原图」describe 前追加新 describe：**

```ts
describe('ImageModule - 阈值化/自适应阈值化实时预览', () => {
  it('进入阈值化显示预览 canvas', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    expect(wrapper.find('.binary-preview').exists()).toBe(false)

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('阈值化'))!.trigger('click')
    await nextTick()
    await nextTick()

    expect(wrapper.find('.binary-preview').exists()).toBe(true)
  })

  it('进入自适应阈值化显示预览 canvas', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('自适应阈值化'))!.trigger('click')
    await nextTick()
    await nextTick()

    expect(wrapper.find('.binary-preview').exists()).toBe(true)
  })

  it('阈值化下「原图」按钮存在，空格快捷键生效', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('阈值化'))!.trigger('click')
    await nextTick()
    await nextTick()

    expect(wrapper.find('.original-toggle').exists()).toBe(true)

    const overlay = wrapper.find('.binary-preview')
    window.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }))
    await nextTick()
    expect(overlay.isVisible()).toBe(false)

    window.dispatchEvent(new KeyboardEvent('keyup', { code: 'Space' }))
    await nextTick()
    expect(overlay.isVisible()).toBe(true)
  })

  it('自适应阈值化下「原图」按钮存在', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('自适应阈值化'))!.trigger('click')
    await nextTick()
    await nextTick()

    expect(wrapper.find('.original-toggle').exists()).toBe(true)
  })
})
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts -t "阈值化/自适应阈值化实时预览"`
预期：FAIL（canvas 未出现，实现未做）；并确认「离开二值化模式隐藏预览 canvas」用例此时仍 PASS（因为阈值化尚未有预览）

- [ ] **步骤 3：实现组件集成**

修改 `frontend/src/components/ImageModule.vue`：

**3a. import 新纯函数**（在现有 imageRange import 行后）：

```ts
import { parseHex, applyInRangeToPixelData, intervalToRange, type RGB } from '@/utils/imageRange'
import { applyThresholdToPixelData, applyAdaptiveThresholdToPixelData } from '@/utils/imageThreshold'
```

**3b. 模板 overlay canvas v-if**（73-76 行）扩展：

```html
<canvas v-if="(activeFn === 'binary' || activeFn === 'interval' || activeFn === 'threshold' || activeFn === 'adaptive') && selectedImage"
  v-show="!showOriginal"
  ref="binaryPreviewCanvasRef"
  class="binary-preview"
  :style="imgStyle" />
```

**3c. 「原图」按钮 v-if**（101 行）扩展：

```html
<button v-if="activeFn === 'binary' || activeFn === 'interval' || activeFn === 'threshold' || activeFn === 'adaptive'"
  class="zoom-btn original-toggle"
  title="按住查看原图"
  @mousedown="onShowOriginalDown"
  @mouseup="showOriginal = false"
  @mouseleave="showOriginal = false">原图</button>
```

**3d. `applyBinaryPreview` 重构为 `applyPreview`**（1687-1718 行）。替换整个函数：

```ts
// ---- 二值化/色差二值化/阈值化/自适应阈值化实时预览 ----

// 自适应邻域统计缓存：只依赖 method+block，C/type/maxval 变化时复用
let adaptiveStatsCache: { method: string; block: number; means: Float32Array } | null = null

function applyPreview() {
  if (activeFn.value !== 'binary' && activeFn.value !== 'interval'
    && activeFn.value !== 'threshold' && activeFn.value !== 'adaptive') return
  if (!sourceCanvas) return
  const canvas = binaryPreviewCanvasRef.value
  if (!canvas) return
  const imgData = (() => {
    try {
      const srcCtx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
      return srcCtx.getImageData(0, 0, sourceCanvas.width, sourceCanvas.height)
    } catch (e) {
      // jsdom 测试环境不支持 getImageData，捕获并告警；生产环境正常
      console.warn('预览失败', e)
      return null
    }
  })()
  if (!imgData) return
  if (activeFn.value === 'binary' || activeFn.value === 'interval') {
    let lower: RGB | null = null
    let upper: RGB | null = null
    if (activeFn.value === 'binary') {
      lower = parseHex(params.binary.lower)
      upper = parseHex(params.binary.upper)
    } else {
      const c = parseHex(params.interval.color)
      if (c) {
        const range = intervalToRange(c, params.interval.interval_value)
        lower = range.lower
        upper = range.upper
      }
    }
    if (!lower || !upper) return
    applyInRangeToPixelData(imgData.data, lower, upper)
  } else if (activeFn.value === 'threshold') {
    const p = params.threshold
    applyThresholdToPixelData(imgData.data, p.type, p.threshold_value, p.max_value)
  } else {
    const p = params.adaptive
    const w = sourceCanvas.width
    const h = sourceCanvas.height
    if (!adaptiveStatsCache || adaptiveStatsCache.method !== p.adaptive_method
      || adaptiveStatsCache.block !== p.block_size) {
      // 重建邻域统计：先取灰度再算统计（复用 getImageData 数据时直接转灰）
      const gray = new Uint8Array(imgData.data.length / 4)
      for (let i = 0, j = 0; i < imgData.data.length; i += 4, j++) {
        gray[j] = Math.round(0.299 * imgData.data[i] + 0.587 * imgData.data[i + 1] + 0.114 * imgData.data[i + 2])
      }
      const means = computeAdaptiveMeansFromGray(gray, w, h, p.adaptive_method, p.block_size)
      adaptiveStatsCache = { method: p.adaptive_method, block: p.block_size, means }
    }
    applyAdaptiveThresholdToPixelData(imgData.data, p.adaptive_method, p.threshold_type,
      p.max_value, p.block_size, p.c_constant, w, h, adaptiveStatsCache.means)
  }
  canvas.width = sourceCanvas.width
  canvas.height = sourceCanvas.height
  canvas.getContext('2d')!.putImageData(imgData, 0, 0)
}
```

**注意**：`computeAdaptiveMeansFromGray` 是任务 2 中 `computeAdaptiveMeans` 的重命名导出——在 `imageThreshold.ts` 中把导出名改为 `computeAdaptiveMeans` 并在组件中按此名 import：

```ts
import { applyThresholdToPixelData, applyAdaptiveThresholdToPixelData, computeAdaptiveMeans } from '@/utils/imageThreshold'
```

并把上面缓存重建段改为：

```ts
      const gray = new Uint8Array(imgData.data.length / 4)
      for (let i = 0, j = 0; i < imgData.data.length; i += 4, j++) {
        gray[j] = Math.round(0.299 * imgData.data[i] + 0.587 * imgData.data[i + 1] + 0.114 * imgData.data[i + 2])
      }
      const means = computeAdaptiveMeans(gray, w, h, p.adaptive_method, p.block_size)
```

（任务 2 中 `toGray` 是内部函数，组件侧直接在 applyPreview 内联同样的灰度转换，避免重复导出。）

**3e. activeFn watch**（1114-1119 行）扩展：

```ts
  if (fn === 'binary' || fn === 'interval' || fn === 'threshold' || fn === 'adaptive') {
    nextTick(() => applyPreview())
  } else {
    clearBinaryPreview()
    adaptiveStatsCache = null
  }
```

**3f. 参数 watch**（1122-1127 行）替换：

```ts
// 预览功能参数变更 → 重算实时预览
watch(() => [params.binary.lower, params.binary.upper,
             params.interval.color, params.interval.interval_value,
             params.threshold.type, params.threshold.threshold_value, params.threshold.max_value,
             params.adaptive.adaptive_method, params.adaptive.threshold_type,
             params.adaptive.max_value, params.adaptive.block_size, params.adaptive.c_constant], () => {
  if (activeFn.value === 'binary' || activeFn.value === 'interval'
    || activeFn.value === 'threshold' || activeFn.value === 'adaptive') {
    applyPreview()
  }
})
```

**3g. 空格快捷键 onKeyDown activeFn 条件**（1701 行）扩展：

```ts
  if (activeFn.value !== 'binary' && activeFn.value !== 'interval'
    && activeFn.value !== 'threshold' && activeFn.value !== 'adaptive') return
```

**3h. 所有 `applyBinaryPreview()` 调用点改名**为 `applyPreview()`（watch 两处；检查全文件无遗漏）。

- [ ] **步骤 4：运行测试验证通过**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：PASS（全部用例，含新 describe 4 条 + 更新的离开用例）

- [ ] **步骤 5：运行纯函数测试确认无回归**

运行：`cd frontend && npx vitest run src/utils/imageThreshold.test.ts`
预期：PASS

- [ ] **步骤 6：Commit**

```bash
git add frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts
git commit -m "feat: 阈值化/自适应阈值化实时预览（applyPreview 统一分发 + 自适应统计缓存 + 按钮/快捷键扩展）"
```

### 任务 4：全量回归并提交

- [ ] **步骤 1：运行前端全量测试**

运行：`cd frontend && npm test`
预期：全部 PASS（44 现有 + 新用例：纯函数 ~20 + 组件 4 ≈ 68）

- [ ] **步骤 2：运行 Python 后端测试确认无波及**

运行：`cd .. && python -m pytest tests/ -q`（项目根目录）
预期：全部 PASS（本次未改后端，仅确认无意外影响）

- [ ] **步骤 3：Commit（如步骤 6 未覆盖的文件）**

检查 `git status`：若 `imageThreshold.ts`/`imageThreshold.test.ts` 已在前序任务提交、组件改动已在任务 3 提交，本任务无新增提交。
