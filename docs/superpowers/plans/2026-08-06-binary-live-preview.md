# 二值化实时预览 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 二值化（inRange）功能增加实时预览：调整颜色下界/上界时，预览区实时显示二值化结果；执行按钮保留。

**架构：** 前端 overlay canvas 逐像素处理。像素判断逻辑（`parseHex` + `applyInRangeToPixelData`）提取为纯函数放入独立工具模块（可单测、绕开 jsdom 不支持 getImageData 的限制）；组件内 `applyBinaryPreview` 负责 canvas 读写（try/catch 包裹，jsdom 下静默跳过）。

**技术栈：** TypeScript / Vue 3 / Vitest

**提交策略：** 本项目采用"全部完成后统一提交"，所有任务跳过 commit 步骤。

---

## 文件结构

| 文件 | 变更 | 职责 |
|------|------|------|
| `frontend/src/utils/imageRange.ts` | 创建 | 纯函数：`parseHex`（#RRGGBB→RGB）+ `applyInRangeToPixelData`（ImageData 逐像素范围判断，与后端 cv2.inRange 语义等价） |
| `frontend/src/utils/imageRange.test.ts` | 创建 | 纯函数单测 |
| `frontend/src/components/ImageModule.vue` | 修改 | 预览 canvas 模板 + `.binary-preview` 样式 + `applyBinaryPreview`/`clearBinaryPreview` + watch/onload 触发 |
| `frontend/src/components/ImageModule.test.ts` | 修改 | 预览 canvas 存在/消失组件测试 |

---

### 任务 1：纯函数 imageRange（TDD）

**文件：**
- 创建：`frontend/src/utils/imageRange.ts`
- 测试：`frontend/src/utils/imageRange.test.ts`

- [ ] **步骤 1：编写失败测试**

创建 `frontend/src/utils/imageRange.test.ts`：

```ts
import { describe, it, expect } from 'vitest'
import { parseHex, applyInRangeToPixelData } from './imageRange'

describe('parseHex', () => {
  it('解析 #RRGGBB 为标准 RGB 分量', () => {
    expect(parseHex('#FF0000')).toEqual({ r: 255, g: 0, b: 0 })
    expect(parseHex('#00ff00')).toEqual({ r: 0, g: 255, b: 0 })
    expect(parseHex('#000000')).toEqual({ r: 0, g: 0, b: 0 })
    expect(parseHex('#ffffff')).toEqual({ r: 255, g: 255, b: 255 })
  })

  it('无 # 前缀的 6 位 hex 也接受', () => {
    expect(parseHex('FF0000')).toEqual({ r: 255, g: 0, b: 0 })
  })

  it('非法值返回 null', () => {
    expect(parseHex('abc')).toBeNull()
    expect(parseHex('#12345')).toBeNull()
    expect(parseHex('#gggggg')).toBeNull()
    expect(parseHex('')).toBeNull()
  })
})

describe('applyInRangeToPixelData', () => {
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

  it('全范围（#000000~#ffffff）全部变白', () => {
    const data = makePixelData([255, 0, 0], [0, 255, 0], [0, 0, 0], [255, 255, 255])
    applyInRangeToPixelData(data, { r: 0, g: 0, b: 0 }, { r: 255, g: 255, b: 255 })
    expect(Array.from(data))
      .toEqual([255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255])
  })

  it('精确范围（#ff0000~#ff0000）只保留纯红，其余变黑', () => {
    const data = makePixelData([255, 0, 0], [254, 0, 0], [255, 1, 0])
    applyInRangeToPixelData(data, { r: 255, g: 0, b: 0 }, { r: 255, g: 0, b: 0 })
    expect(Array.from(data)).toEqual([255, 255, 255, 255, 0, 0, 0, 255, 0, 0, 0, 255])
  })

  it('范围不含的颜色全部变黑', () => {
    const data = makePixelData([0, 255, 0], [0, 0, 255])
    applyInRangeToPixelData(data, { r: 255, g: 0, b: 0 }, { r: 255, g: 0, b: 0 })
    expect(Array.from(data)).toEqual([0, 0, 0, 255, 0, 0, 0, 255])
  })

  it('alpha 通道保持 255', () => {
    const data = makePixelData([10, 20, 30])
    applyInRangeToPixelData(data, { r: 0, g: 0, b: 0 }, { r: 255, g: 255, b: 255 })
    expect(data[3]).toBe(255)
  })
})
```

- [ ] **步骤 2：运行测试确认失败**

运行：`cd frontend && npx vitest run src/utils/imageRange.test.ts`
预期：FAIL，`Failed to resolve import './imageRange'`

- [ ] **步骤 3：实现纯函数**

创建 `frontend/src/utils/imageRange.ts`：

```ts
// 二值化实时预览的像素处理纯函数
// 与后端 cv2.inRange 语义等价：逐通道 [lower, upper] 闭区间比较，范围内 255，范围外 0

export interface RGB {
  r: number
  g: number
  b: number
}

export function parseHex(hex: string): RGB | null {
  let s = hex.trim()
  if (s.startsWith('#')) s = s.slice(1)
  if (s.length !== 6) return null
  const r = parseInt(s.slice(0, 2), 16)
  const g = parseInt(s.slice(2, 4), 16)
  const b = parseInt(s.slice(4, 6), 16)
  if (Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)) return null
  return { r, g, b }
}

// 就地修改 ImageData.data（RGBA 顺序）：范围内像素变白（255），范围外变黑（0），alpha 恒 255
export function applyInRangeToPixelData(
  data: Uint8ClampedArray,
  lower: RGB,
  upper: RGB,
): void {
  for (let i = 0; i < data.length; i += 4) {
    const r = data[i]
    const g = data[i + 1]
    const b = data[i + 2]
    const hit = r >= lower.r && r <= upper.r
      && g >= lower.g && g <= upper.g
      && b >= lower.b && b <= upper.b
    const v = hit ? 255 : 0
    data[i] = v
    data[i + 1] = v
    data[i + 2] = v
    data[i + 3] = 255
  }
}
```

- [ ] **步骤 4：运行测试确认通过**

运行：`cd frontend && npx vitest run src/utils/imageRange.test.ts`
预期：PASS，9 个用例全部通过

- [ ] **步骤 5：Commit（跳过——统一提交策略）**

---

### 任务 2：组件集成（ImageModule.vue）

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：模板新增预览 canvas**

`<img>` 元素（含 `:style="imgStyle"` 的那个）之后、放大镜 canvas 之前（约 71 行 `</img>` 与 72 行 magnifier 之间）新增：

```html
        <canvas v-if="activeFn === 'binary' && selectedImage"
          ref="binaryPreviewCanvasRef"
          class="binary-preview"
          :style="imgStyle" />
```

- [ ] **步骤 2：CSS 新增 `.binary-preview`**

`.crop-overlay` 样式（约 1975 行）之前新增：

```css
.binary-preview {
  position: absolute; top: 0; left: 0;
  pointer-events: none; z-index: 4;
}
```

- [ ] **步骤 3：script 顶部引入纯函数**

现有 import 区域（`import { useDevices } from '@/composables/useDevices'` 附近）新增：

```ts
import { parseHex, applyInRangeToPixelData } from '@/utils/imageRange'
```

（若项目已有其他 `@/` 别名 import 则紧随其后；确认 vite.config.ts 已配置 `@` → `src` 别名——已存在）

- [ ] **步骤 4：新增预览 canvas ref 与处理函数**

`magnifierCanvasRef` 声明附近（约 559 行）新增 ref：

```ts
const binaryPreviewCanvasRef = ref<HTMLCanvasElement | null>(null)
```

`applyBinaryPreview` 与 `clearBinaryPreview` 函数放在 `drawCropOverlay` 函数之前（约 1519 行前），保持预览相关逻辑聚集：

```ts
// ---- 二值化实时预览 ----
function applyBinaryPreview() {
  if (activeFn.value !== 'binary' || !sourceCanvas) return
  const canvas = binaryPreviewCanvasRef.value
  if (!canvas) return
  const lower = parseHex(params.binary.lower)
  const upper = parseHex(params.binary.upper)
  if (!lower || !upper) return
  try {
    const srcCtx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
    const imgData = srcCtx.getImageData(0, 0, sourceCanvas.width, sourceCanvas.height)
    applyInRangeToPixelData(imgData.data, lower, upper)
    canvas.width = sourceCanvas.width
    canvas.height = sourceCanvas.height
    canvas.getContext('2d')!.putImageData(imgData, 0, 0)
  } catch {
    // jsdom 测试环境不支持 getImageData，静默跳过；生产环境正常
  }
}

function clearBinaryPreview() {
  const canvas = binaryPreviewCanvasRef.value
  if (canvas) canvas.width = 0
}
```

- [ ] **步骤 5：watch(activeFn) 增加 binary 分支**

`watch(activeFn, (fn) => { ... })` 回调（约 1024 行）内、`else if (fn === 'color-picker')` 分支之前（约 1042 行）新增：

```ts
  if (fn === 'binary') {
    nextTick(() => applyBinaryPreview())
  } else {
    clearBinaryPreview()
  }
```

- [ ] **步骤 6：新增颜色参数 watch**

`watch(activeFn, ...)` 之后（约 1045 行后）新增：

```ts
// 二值化颜色参数变更 → 重算实时预览
watch(() => [params.binary.lower, params.binary.upper], () => {
  if (activeFn.value === 'binary') {
    applyBinaryPreview()
  }
})
```

- [ ] **步骤 7：sourceCanvas 就绪后重算预览**

`buildSourceCanvas` 的 onload 回调（约 765-770 行，`ctx.drawImage(image, 0, 0)` 之后）新增：

```ts
    if (activeFn.value === 'binary') {
      applyBinaryPreview()
    }
```

- [ ] **步骤 8：验证构建与既有测试**

运行：`cd frontend && npm run build && npx vitest run src/components/ImageModule.test.ts src/utils/imageRange.test.ts`
预期：vue-tsc 无类型错误；既有 19 个组件测试 + 9 个纯函数测试全部通过

- [ ] **步骤 9：Commit（跳过——统一提交策略）**

---

### 任务 3：组件测试（预览 canvas 存在/消失）

**文件：**
- 修改：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：新增测试用例（文件末尾新增 describe 块）**

```ts
describe('ImageModule - 二值化实时预览', () => {
  it('进入二值化模式显示预览 canvas', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    expect(wrapper.find('.binary-preview').exists()).toBe(false)

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick() // watch(activeFn) → nextTick(applyBinaryPreview)

    expect(wrapper.find('.binary-preview').exists()).toBe(true)
  })

  it('离开二值化模式隐藏预览 canvas', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick()
    expect(wrapper.find('.binary-preview').exists()).toBe(true)

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('阈值化'))!.trigger('click')
    await nextTick()

    expect(wrapper.find('.binary-preview').exists()).toBe(false)
  })
})
```

（说明：进入二值化模式后 watch(activeFn) 触发 `nextTick(applyBinaryPreview)`，jsdom 下 getImageData 抛错被 try/catch 吞掉，测试断言的是 canvas 的存在性而非像素内容——像素逻辑已在任务 1 纯函数测试中覆盖）

- [ ] **步骤 2：运行组件测试确认通过**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：PASS，21 个用例全部通过（原 19 + 新 2）

- [ ] **步骤 3：Commit（跳过——统一提交策略）**

---

### 任务 4：全量验证

- [ ] **步骤 1：前端全量测试 + 构建**

运行：`cd frontend && npm run test && npm run build`
预期：全部 PASS（含 utils 9 个 + 组件 21 个），vue-tsc 无类型错误

- [ ] **步骤 2：手动验证清单（需要用户操作）**

启动应用后在图片模块验证：
1. 选一张彩色图 → 二值化模式 → 预览区立即显示二值化结果（默认全范围应为全白图）
2. 选色器把下界设为图中主色调 → 预览实时更新（主色调区域变白，其余变黑）
3. 点「吸取下界」→ 点击图片某处 → 颜色填入且预览实时更新
4. 上界 < 下界 → 预览全黑，执行时后端报错提示
5. 缩放/平移时预览跟随；离开二值化 → 恢复原图
6. 放大镜在预览模式下仍显示原图局部（辅助选色）
7. 大图（截图分辨率）下拖动选色器无明显卡顿；若卡顿则加 200ms 防抖（规格中预留项）

- [ ] **步骤 3：Commit（如全部完成后统一提交）**

```bash
git add -A
git commit -m "feat: 二值化实时预览（overlay canvas 逐像素，支持选色/吸取实时反馈）"
```

---

## 自检记录

- **规格覆盖度：** 规格第 1 节（预览 canvas 模板/CSS/函数/触发）→ 任务 2；第 2 节（执行与交互不变）→ 无代码改动，任务 4 手动验证确认；第 3 节（纯函数测试 + 组件测试）→ 任务 1、任务 3；边界情况（jsdom 静默、防抖预留、放大镜原图、切图/切功能）→ 任务 2 try/catch + watch 分支 + onload 回调 + 任务 4 验证清单。
- **占位符扫描：** 无 TODO/待定；所有步骤含完整代码。
- **类型一致性：** `parseHex`/`applyInRangeToPixelData` 签名在 imageRange.ts、组件 import、测试中一致；`RGB` 接口三处统一；`applyBinaryPreview`/`clearBinaryPreview` 命名在任务 2 各处一致。
