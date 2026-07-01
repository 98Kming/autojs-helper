# 适应窗口按钮重新设计

> 日期：2026-07-01 · 状态：已确认

## 概述

将 ImageModule.vue 预览区底栏的"适应窗口"按钮图标从 Unicode 字符 `⊡` 替换为 SVG 四角缩放图标，提高可识别性。

## 变更范围

只改一个文件：`frontend/src/components/ImageModule.vue`

## 修改内容

### 图标替换

**当前（第 88 行）：**
```html
<button class="zoom-btn fit-btn" @click="resetView" title="适应窗口">⊡</button>
```

**替换为：**
```html
<button class="zoom-btn fit-btn" @click="resetView" title="适应窗口">
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
    <path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/>
  </svg>
</button>
```

### CSS 调整

移除 `.fit-btn { font-size: 14px; }`（图标按钮不再需要单独放大字号），改为 flex 居中布局让 SVG 在按钮内居中。

```css
.fit-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}
```

## 交互状态

| 状态 | 效果 |
|------|------|
| 默认 | 灰色边框 + 灰色图标（同其他缩放按钮） |
| Hover | 边框/图标变主题色 |
| Active/按下 | 主题色填充背景，白色图标 |

## 文件参考

- 视觉原型：`.superpowers/brainstorm/1605-1782872452/content/fit-btn-options.html`
- 细化效果：`.superpowers/brainstorm/1605-1782872452/content/fit-btn-refined.html`
