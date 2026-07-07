# 识图搜索区域新增"右下坐标"模式

## 概述

在识图功能的"限定搜索区域"中，新增一种坐标输入模式：由左上角 (x₁, y₁) 和右下角 (x₂, y₂) 定义区域，替代现有的左上角 + 宽高模式。两种模式通过 checkbox 切换。

## 前端变更

### 数据模型

`params.recognize` 新增字段：

```ts
recognize: {
  threshold: 0.9,
  regionEnabled: false,
  // xywh 模式参数（现有，不变）
  region_x: 0, region_y: 0, region_w: 100, region_h: 100,
  // xyxy 模式参数（新增）
  region_x2: 100, region_y2: 100,
  // 模式切换（新增）
  regionMode: 'xywh',    // 'xywh' | 'xyxy'
  filename: ''
}
```

### 模板变更

折叠面板 "限定搜索区域" 内：

```
□ 使用右下坐标    ← 新增 checkbox，双向绑定 regionMode === 'xyxy'
```

- 第一行 X/Y（X₁/Y₁）共用，根据 regionMode 切换标签文字
- 第二行用 `v-if` 条件渲染两组不同的输入框
- 未勾选：显示「X」「Y」「宽度」「高度」
- 勾选后：显示「X₁」「Y₁」「X₂」「Y₂」

### 执行逻辑

`executeFindImage()` 构造 region 时做转换：

```ts
if (regionMode === 'xyxy') {
  region = { x: region_x, y: region_y, w: region_x2 - region_x, h: region_y2 - region_y }
} else {
  region = { x: region_x, y: region_y, w: region_w, h: region_h }
}
```

### 提交前校验

xyxy 模式下，region_x2 > region_x 且 region_y2 > region_y，否则提示用户调整。

## 后端变更

无。前端计算 w/h 后调用现有 API。

## 影响范围

- 仅 `frontend/src/components/ImageModule.vue` — 约 +20 行模板 +10 行逻辑
- `pywebview.d.ts` 不变
- 后端不变
