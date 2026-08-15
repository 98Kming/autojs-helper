# 二值化实时预览「按住看原图」设计

## 概述

二值化/色差二值化功能的实时预览（overlay canvas 逐像素）增加「按住看原图」交互：默认显示二值化效果（现状不变），按住按钮期间临时显示原图，松开立即恢复预览。用于对比原图与二值化效果。

已确认的需求决策：

| 决策点 | 选择 |
|---|---|
| 核心行为 | 按住按钮临时显示原图，松开恢复预览 |
| 交互方式 | 信息栏按钮按住（非点击切换、非键盘） |
| 适用功能 | 仅二值化（binary）/色差二值化（interval） |
| 实现方式 | v-show 控制 overlay canvas（不销毁画布、不重算） |

## 交互设计

- 按钮「按住看原图」放在信息栏（info-bar）「放大镜」开关旁边，仅 `activeFn === 'binary' || 'interval'` 时显示
- 鼠标按下（mousedown）→ 隐藏二值化 overlay，露出原图
- 松开（mouseup）或移出按钮（mouseleave）→ 恢复预览
- 按住期间把鼠标拖到按钮外再松手也能正确恢复：mousedown 时挂 window 级一次性 mouseup 监听

## 实现要点（ImageModule.vue）

### 状态

```ts
const showOriginal = ref(false)
```

### 模板

- overlay canvas（binary-preview，当前 `v-if`）改 `v-show="!showOriginal"`——v-show 保留画布内容，松开无需重算
- 信息栏新增按钮：

```html
<button
  v-if="activeFn === 'binary' || activeFn === 'interval'"
  class="zoom-btn"
  @mousedown="onShowOriginalDown"
  @mouseup="showOriginal = false"
  @mouseleave="showOriginal = false"
  title="按住查看原图">原图</button>
```

### 事件

```ts
function onShowOriginalDown() {
  showOriginal.value = true
  // 按住后拖出按钮再松手，mouseup 不会落到按钮上：挂 window 一次性监听兜底
  const release = () => { showOriginal.value = false; window.removeEventListener('mouseup', release) }
  window.addEventListener('mouseup', release)
}
```

### 边界处理

- 切换功能（watch activeFn）时重置 `showOriginal = false`（离开 binary/interval 后按钮消失，状态不可残留）
- 按住期间不停止 `applyBinaryPreview` 的计算 watch——v-show 隐藏的是展示层，参数仍在变化时照常计算，松开即见最新结果，无需特殊处理
- 与放大镜、pan/zoom 无交互冲突：按钮是独立元素，不拦截图片事件

## 测试（ImageModule.test.ts）

新增用例：

1. 「按住看原图」按钮仅在 binary/interval 功能下存在（screenshot 功能下不存在）
2. 二值化功能下：mousedown 后 overlay canvas 隐藏（`v-show` 为 false / 不可见），window mouseup 后恢复显示
3. 按住后拖出按钮松开（触发 window mouseup）仍恢复显示

## 非目标（YAGNI）

- 不做持久化配置（刷新后恢复默认）
- 不做键盘快捷键（空格/Shift）
- 不做「点击切换」的常驻开关
- 不优化按住期间的预览计算逻辑（计算与展示解耦，现状足够）
