# 取色功能实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 为 ImageModule 新增取色功能——点击预览图采样坐标和颜色，列表展示，支持复制。

**架构：** 全前端实现，扩展 ImageModule.vue。新增 `取色` 功能按钮 + 参数区取色列表 + 点击采样逻辑。复用已有放大镜的 `sourceCanvas` 和坐标转换。

**技术栈：** Vue 3, TypeScript, Element Plus, Vitest

---

### 任务 1：设计文档与功能按钮

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：functions 数组新增取色按钮**

在 `functions` 数组（约第 375 行）的 `{ key: 'recognize', ... }` 后追加：

```typescript
{ key: 'color-picker', label: '取色', icon: '🎨' },
```

- [ ] **步骤 2：params 新增 colorPicker 占位**

在 `params` reactive（约第 390 行）的最后一个属性后追加：

```typescript
colorPicker: { filename: '' },
```

- [ ] **步骤 3：params-area 新增取色模板**

在 `activeFn === 'recognize'` 模板块后面、`</div>` 闭合前插入取色模板：

```html
<!-- 取色 -->
<template v-if="activeFn === 'color-picker'">
  <div v-if="!selectedImage" class="param-group">
    <label class="param-label">请先选择一张图片</label>
  </div>
  <div v-else class="color-picker-panel">
    <div class="color-picker-toolbar" style="display: flex; gap: 6px;">
      <el-button size="small" @click="clearSamples">清空全部</el-button>
      <el-button size="small" @click="copyAllSamples">复制全部</el-button>
    </div>
    <div class="color-picker-list" ref="sampleListRef"
      style="margin-top: 8px; max-height: 300px; overflow-y: auto; user-select: text; font-size: 11px; font-family: Consolas, monospace;">
      <div v-for="s in samples" :key="s.id" class="sample-item"
        style="display: flex; align-items: center; gap: 6px; padding: 2px 0;">
        <span class="sample-swatch"
          :style="{ display: 'inline-block', width: '12px', height: '12px', background: s.hex, border: '1px solid rgba(0,0,0,0.15)', borderRadius: '2px', userSelect: 'none' }"></span>
        <span>#{{ s.id }}&nbsp;&nbsp;({{ s.x }}, {{ s.y }})&nbsp;&nbsp;{{ s.hex }}&nbsp;&nbsp;{{ s.intValue }}</span>
      </div>
      <div v-if="samples.length === 0" class="sample-empty">
        <label class="param-label" style="margin-top: 16px;">点击图片完成取色</label>
      </div>
    </div>
  </div>
</template>
```

- [ ] **步骤 4：exec-area 在取色模式下隐藏**

修改 exec-area 的 v-if 条件，在取色模式下不显示文件名输入和执行按钮：

将：
```html
<div v-if="activeFn !== 'screenshot'" class="param-group">
```
改为：
```html
<div v-if="activeFn !== 'screenshot' && activeFn !== 'color-picker'" class="param-group">
```

并将 exec-btn 的显示条件也包一层，或直接在取色模式下隐藏整个 exec-area：

在 `exec-area` 的 div 上加条件：
```html
<div v-if="activeFn !== 'color-picker'" class="exec-area">
```

- [ ] **步骤 5：updateSuggestedFilename 增加 color-picker 分支**

在 `updateSuggestedFilename` 函数中，`activeFn === 'recognize'` 的 `if` 之后新增：

```typescript
} else if (fn === 'color-picker' && selectedImage.value) {
  // 取色不需要生成文件名
```

- [ ] **步骤 6：executeByFunction 增加 color-picker 路由**

在 `executeByFunction` 的 switch 中：

```typescript
case 'color-picker': return // 取色不需要执行
```

### 任务 2：采样状态与交互逻辑

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：定义 ColorSample 类型和响应式状态**

在 `recognizeResults` 定义（约第 484 行）附近新增：

```typescript
interface ColorSample {
  id: number
  x: number
  y: number
  hex: string
  intValue: number
  rgb: [number, number, number]
}

const samples = reactive<ColorSample[]>([])
let sampleIdCounter = 1
```

- [ ] **步骤 2：实现 createSample 函数**

在 `recognizeResults` 相关逻辑后面、生命周期之前新增：

```typescript
function createSample() {
  if (!mouseOnImage.value || !sourceCanvas) return
  const { x, y } = cursorPixel.value
  const ctx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
  const [r, g, b] = ctx.getImageData(x, y, 1, 1).data
  const hex = `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`.toUpperCase()
  const intValue = (r << 16) | (g << 8) | b
  samples.push({ id: sampleIdCounter++, x, y, hex, intValue, rgb: [r, g, b] })
}
```

- [ ] **步骤 3：实现 clearSamples 和 copyAllSamples**

```typescript
function clearSamples() {
  samples.length = 0
}

async function copyAllSamples() {
  const text = samples.map(s => `#${s.id}  (${s.x}, ${s.y})  ${s.hex}  ${s.intValue}`).join('\n')
  if (!text) return
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制全部取色记录')
  } catch {
    ElMessage.error('复制失败')
  }
}
```

- [ ] **步骤 4：图片点击事件——取色模式下采样**

在 `onMouseUp` 函数（约第 655 行）中，末尾追加取色逻辑：

```typescript
// 取色模式：鼠标抬起时采样
if (activeFn.value === 'color-picker' && mouseOnImage.value) {
  createSample()
}
```

注意：放大镜取色已在 `onMouseMove` 中更新 `cursorPixel`，点击时直接使用即可。

- [ ] **步骤 5：切换功能时清空 sampleListRef 引用**

`watch(activeFn, ...)` 中新增：

```typescript
} else if (fn === 'color-picker') {
  // 无需额外操作
}
```

### 任务 3：测试

**文件：**
- 修改：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：编写功能按钮渲染测试**

在 `ImageModule - 表格自适应高度` describe 块内新增：

```typescript
it('取色功能按钮存在', async () => {
  const wrapper = mount(ImageModule, { attachTo: document.body })
  await new Promise(r => setTimeout(r, 50))
  await nextTick()

  const buttons = wrapper.findAll('.fn-btn')
  const colorPickerBtn = buttons.find(b => b.text().includes('取色'))
  expect(colorPickerBtn).toBeDefined()
})

it('取色模式提示文案', async () => {
  const wrapper = mount(ImageModule, { attachTo: document.body })
  await new Promise(r => setTimeout(r, 50))
  await nextTick()

  // 点击取色按钮
  const buttons = wrapper.findAll('.fn-btn')
  const colorPickerBtn = buttons.find(b => b.text().includes('取色'))!
  await colorPickerBtn.trigger('click')
  await nextTick()

  // 无选中图片时显示提示
  expect(wrapper.text()).toContain('请先选择一张图片')
})
```

- [ ] **步骤 2：运行测试**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：PASS

- [ ] **步骤 3：Commit**

```bash
git add docs/superpowers/specs/2026-07-08-color-picker-design.md docs/superpowers/plans/2026-07-08-color-picker-plan.md frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts
git commit -m "feat(ImageModule): 取色功能——点击采样坐标与颜色值"
```
