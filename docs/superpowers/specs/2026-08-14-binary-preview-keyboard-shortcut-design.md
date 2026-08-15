# 「按住看原图」快捷键设计

## 概述

为「按住看原图」功能（[2026-08-14-binary-preview-toggle-design.md](2026-08-14-binary-preview-toggle-design.md)）增加快捷键：在二值化/色差二值化功能下，按住**空格键**临时显示原图（隐藏二值化 overlay），松开恢复。与「原图」按钮行为完全一致，共用 `showOriginal` 状态。

已确认的需求决策：

| 决策点 | 选择 |
|---|---|
| 按键 | 空格（`e.code === 'Space'`） |
| 生效范围 | 仅 binary/interval 功能（与按钮显示条件一致） |
| 与按钮关系 | 共用 `showOriginal`，两条触发路径互不干扰 |
| 监听层级 | window 级 keydown/keyup + blur 兜底 |

## 实现要点（ImageModule.vue）

### 监听注册

- `onMounted` 注册三个 window 监听（与现有 paste 监听并列）：
  - `keydown`：`e.code === 'Space'` 且 `activeFn` 为 binary/interval 且焦点不在可编辑元素 → `showOriginal = true`
  - `keyup`：`e.code === 'Space'` → `showOriginal = false`
  - `blur`：window 失焦（切换窗口/浏览器导致 keyup 丢失）→ `showOriginal = false`
- `onBeforeUnmount` 全部移除

### 可编辑元素排除

keydown 时检查 `e.target`：`HTMLInputElement`/`HTMLTextAreaElement`/`HTMLSelectElement` 或 `isContentEditable` 为 true 时忽略——打字输入空格不触发显示原图。（keydown 的 target 即当前聚焦元素，无需额外查 activeElement）

### 与按钮共存

- 按钮自身 `@mouseup`/`@mouseleave` 置 false 的路径不变；快捷键路径只增不减
- 焦点在「原图」按钮上按空格：keydown 仍触发（按钮是可点击元素，非可编辑元素），行为与 mousedown 一致，无冲突

### 边界情况

- 空格 keydown 后 window blur（keyup 丢失）→ blur 兜底重置，不卡状态
- 空格按住期间切换功能 → 现有 `watch(activeFn)` 已重置 `showOriginal`，keyup 仍会置 false，幂等无害

## 测试（ImageModule.test.ts）

新增 describe「按住看原图 - 空格快捷键」，4 条用例：

1. binary/interval 功能下（it.each 覆盖两个功能）：keydown Space → `.binary-preview` 不可见；keyup Space → 恢复可见
2. 焦点在 input 元素时 keydown Space 不触发（overlay 仍可见）
3. keydown Space 后 window blur → overlay 恢复可见
4. keydown Space 阻止默认行为（`evt.defaultPrevented === true`，防页面滚动/焦点在按钮上时误触发 click）

测试模拟：`window.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }))`；焦点元素用 `document.body` 内 mount 的 input 并 focus 模拟；input 聚焦用例把 keydown 派发到 input 上（`bubbles: true`）冒泡到 window 监听，模拟真实路径。

注：初稿的「非 binary/interval 功能按空格不触发」用例已移除——`showOriginal` 未 `defineExpose` 无法直接断言，且非 binary/interval 功能下 `.binary-preview` 本身不渲染（断言恒真），无区分力；该行为由实现中的 `activeFn` 守卫（配合代码审查）覆盖。

## 非目标（YAGNI）

- 不做自定义快捷键配置
- 不做 Shift 等第二按键（用户已确认只要空格）
- 不改动按钮交互与现有 watch 重置逻辑
