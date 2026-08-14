# 二值化实时预览「按住看原图」实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 二值化/色差二值化功能下，按住信息栏「原图」按钮临时隐藏二值化 overlay 显示原图，松开恢复预览。

**架构：** 纯前端改动。新增 `showOriginal` ref 控制 overlay canvas 的 `v-show`；按钮 mousedown 置 true，mouseup/mouseleave 置 false，并用 window 级一次性 mouseup 监听兜底「按住后拖出按钮再松手」的场景。v-show 不销毁画布，恢复无需重算。

**技术栈：** Vue 3（script setup）、Element Plus、Vitest + @vue/test-utils + jsdom

**规格：** [2026-08-14-binary-preview-toggle-design.md](../specs/2026-08-14-binary-preview-toggle-design.md)

---

## 文件结构

- 修改：`frontend/src/components/ImageModule.vue` — 模板（canvas v-show、信息栏按钮）+ 脚本（showOriginal 状态、onShowOriginalDown 事件、activeFn watch 重置）
- 修改：`frontend/src/components/ImageModule.test.ts` — 新增「按住看原图」describe 测试

## 关键现有代码位置（实现前先读）

- 模板 overlay canvas：`frontend/src/components/ImageModule.vue:73-76`（v-if 渲染 `.binary-preview`）
- 信息栏：`frontend/src/components/ImageModule.vue:96-99`（`.magnifier-toggle` 放大镜开关所在行）
- 状态声明区：`frontend/src/components/ImageModule.vue:625-637`（`magnifierEnabled` 等）
- activeFn watch：`frontend/src/components/ImageModule.vue:1084-1111`
- 测试功能切换模式：`frontend/src/components/ImageModule.test.ts:424`（`wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')`）

---

### 任务 1：编写失败的测试

**文件：**
- 测试：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：在「二值化实时预览」describe 之后新增测试**

在 `describe('ImageModule - 二值化实时预览', ...)` 块结束（约 450 行）后追加：

```ts
describe('ImageModule - 按住看原图', () => {
  it('「原图」按钮仅在二值化/色差二值化功能下存在', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    // 默认截图功能：无按钮
    expect(wrapper.find('.original-toggle').exists()).toBe(false)

    // 进入二值化：按钮出现
    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    expect(wrapper.find('.original-toggle').exists()).toBe(true)

    // 离开二值化：按钮消失
    await wrapper.findAll('.fn-btn').find(b => b.text().includes('阈值化'))!.trigger('click')
    await nextTick()
    expect(wrapper.find('.original-toggle').exists()).toBe(false)
  })

  it('按住显示原图（overlay 隐藏），window mouseup 后恢复预览', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick() // watch(activeFn) → nextTick(applyBinaryPreview)

    const overlay = wrapper.find('.binary-preview')
    expect(overlay.isVisible()).toBe(true)

    // mousedown → overlay 隐藏（原图露出）
    await wrapper.find('.original-toggle').trigger('mousedown')
    await nextTick()
    expect(overlay.isVisible()).toBe(false)

    // 模拟按住后拖出按钮再松手（window 级 mouseup 兜底）
    window.dispatchEvent(new MouseEvent('mouseup'))
    await nextTick()
    expect(overlay.isVisible()).toBe(true)
  })
})
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts -t "按住看原图"`
预期：FAIL，`wrapper.find('.original-toggle')` 找不到元素（元素不存在）

### 任务 2：实现「按住看原图」

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：overlay canvas 加 v-show**

`frontend/src/components/ImageModule.vue:73-76`，`v-if` 后加 `v-show="!showOriginal"`：

```html
<canvas v-if="(activeFn === 'binary' || activeFn === 'interval') && selectedImage"
  v-show="!showOriginal"
  ref="binaryPreviewCanvasRef"
  class="binary-preview"
  :style="imgStyle" />
```

- [ ] **步骤 2：信息栏加「原图」按钮**

`frontend/src/components/ImageModule.vue:97-99`（放大镜 checkbox 之后）插入：

```html
<button v-if="activeFn === 'binary' || activeFn === 'interval'"
  class="zoom-btn original-toggle"
  title="按住查看原图"
  @mousedown="onShowOriginalDown"
  @mouseup="showOriginal = false"
  @mouseleave="showOriginal = false">原图</button>
```

- [ ] **步骤 3：声明状态与事件函数**

在 `magnifierEnabled` 声明附近（`frontend/src/components/ImageModule.vue:628`）加：

```ts
const showOriginal = ref(false)
```

在 `applyBinaryPreview` 函数之前（`frontend/src/components/ImageModule.vue:1679` 注释行前）加：

```ts
function onShowOriginalDown() {
  showOriginal.value = true
  // 按住后拖出按钮再松手时 mouseup 不会落在按钮上：挂 window 一次性监听兜底
  const release = () => {
    showOriginal.value = false
    window.removeEventListener('mouseup', release)
  }
  window.addEventListener('mouseup', release)
}
```

- [ ] **步骤 4：切换功能时重置状态**

`watch(activeFn, ...)`（`frontend/src/components/ImageModule.vue:1084-1088`）内，在 `params.interval.pickTarget = null` 后加：

```ts
showOriginal.value = false
```

- [ ] **步骤 5：运行新测试验证通过**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts -t "按住看原图"`
预期：PASS（2 个用例）

### 任务 3：全量回归并提交

- [ ] **步骤 1：运行前端全量测试**

运行：`cd frontend && npm test`
预期：全部 PASS（现有「二值化实时预览」用例用 `.exists()` 断言不受 v-show 影响，仍通过）

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts
git commit -m "feat: 二值化实时预览新增「按住看原图」按钮（按住隐藏 overlay 对比原图）"
```
