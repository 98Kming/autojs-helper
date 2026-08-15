# 「按住看原图」空格快捷键实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 二值化/色差二值化功能下，按住空格键临时显示原图（隐藏二值化 overlay），松开恢复。

**架构：** 纯前端改动。onMounted 注册 window 级 keydown/keyup/blur 三个监听，与「原图」按钮共用 `showOriginal` 状态；keydown 检查 `e.code === 'Space'`、activeFn 为 binary/interval、焦点不在可编辑元素三条件；onBeforeUnmount 移除全部监听。

**技术栈：** Vue 3（script setup）、Element Plus、Vitest + @vue/test-utils + jsdom

**规格：** [2026-08-14-binary-preview-keyboard-shortcut-design.md](../specs/2026-08-14-binary-preview-keyboard-shortcut-design.md)

---

## 文件结构

- 修改：`frontend/src/components/ImageModule.vue` — 新增 onKeyDown/onKeyUp/onBlurReset 函数，onMounted 注册、onBeforeUnmount 清理
- 修改：`frontend/src/components/ImageModule.test.ts` — 新增「按住看原图 - 空格快捷键」describe 4 条用例

## 关键现有代码位置（实现前先读）

- `showOriginal` 状态：`frontend/src/components/ImageModule.vue:636`
- `onMounted`（paste 监听注册处）：`frontend/src/components/ImageModule.vue:1875-1913`
- `onBeforeUnmount`（paste 监听清理处）：`frontend/src/components/ImageModule.vue:1915-1919`
- 既有「按住看原图」describe（追加在其后）：`frontend/src/components/ImageModule.test.ts:448-497`
- 测试功能切换模式：`ImageModule.test.ts:424`（`wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')`）

---

### 任务 1：编写失败的测试

**文件：**
- 测试：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：在「按住看原图」describe 之后追加测试**

在现有 `describe('ImageModule - 按住看原图', ...)` 块结束（约 497 行）后追加：

```ts
describe('ImageModule - 按住看原图 - 空格快捷键', () => {
  it('空格按住显示原图，松开恢复', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick()

    const overlay = wrapper.find('.binary-preview')
    expect(overlay.isVisible()).toBe(true)

    window.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }))
    await nextTick()
    expect(overlay.isVisible()).toBe(false)

    window.dispatchEvent(new KeyboardEvent('keyup', { code: 'Space' }))
    await nextTick()
    expect(overlay.isVisible()).toBe(true)
  })

  it('输入框聚焦时按空格不触发', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick()

    // 真实场景模拟：keydown 派发到聚焦的 input 上，冒泡到 window 监听
    const input = document.createElement('input')
    document.body.appendChild(input)
    input.focus()
    input.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space', bubbles: true }))
    await nextTick()

    expect(wrapper.find('.binary-preview').isVisible()).toBe(true)
    input.remove()
  })

  it('非二值化功能下按空格不触发', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    // 进入阈值化（非 binary/interval，无 overlay）
    await wrapper.findAll('.fn-btn').find(b => b.text().includes('阈值化'))!.trigger('click')
    await nextTick()
    await nextTick()

    window.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }))
    await nextTick()
    // 不应产生任何 overlay
    expect(wrapper.find('.binary-preview').exists()).toBe(false)
  })

  it('空格按住时窗口失焦恢复原图', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick()

    window.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }))
    await nextTick()
    expect(wrapper.find('.binary-preview').isVisible()).toBe(false)

    window.dispatchEvent(new Event('blur'))
    await nextTick()
    expect(wrapper.find('.binary-preview').isVisible()).toBe(true)
  })
})
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts -t "空格快捷键"`
预期：3 个用例 FAIL（it.each 展开的「二值化」「色差二值化」按住显示原图 + 「窗口失焦恢复」——监听未实现，keydown 后 overlay 仍可见）；「输入框聚焦不触发」是防护性断言，无实现时天然 PASS，属正常

### 任务 2：实现空格快捷键

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：新增三个监听处理函数**

在 `onShowOriginalDown` 函数之后（约 1697 行后）追加：

```ts
function onKeyDown(e: KeyboardEvent) {
  if (e.code !== 'Space') return
  if (activeFn.value !== 'binary' && activeFn.value !== 'interval') return
  const t = e.target as HTMLElement | null
  if (t && (t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement
    || t instanceof HTMLSelectElement || t.isContentEditable)) return
  showOriginal.value = true
}

function onKeyUp(e: KeyboardEvent) {
  if (e.code !== 'Space') return
  showOriginal.value = false
}

function onBlurReset() {
  // 窗口失焦时 keyup 可能丢失，兜底重置避免状态卡住
  showOriginal.value = false
}
```

- [ ] **步骤 2：onMounted 注册监听**

`frontend/src/components/ImageModule.vue:1912`（`document.addEventListener('paste', onPaste)` 行后）追加：

```ts
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('blur', onBlurReset)
```

- [ ] **步骤 3：onBeforeUnmount 移除监听**

`frontend/src/components/ImageModule.vue:1918`（`document.removeEventListener('paste', onPaste)` 行后）追加：

```ts
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('blur', onBlurReset)
```

- [ ] **步骤 4：运行新测试验证通过**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts -t "空格快捷键"`
预期：PASS（4 个用例）

- [ ] **步骤 5：运行「按住看原图」全组确认无回归**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts -t "按住看原图"`
预期：PASS（6 个用例：按钮 2 + 快捷键 4）

### 任务 3：全量回归并提交

- [ ] **步骤 1：运行前端全量测试**

运行：`cd frontend && npm test`
预期：全部 PASS（39 现有 + 4 新增 = 43）

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts
git commit -m "feat: 「按住看原图」新增空格快捷键（window keydown/keyup + blur 兜底）"
```
