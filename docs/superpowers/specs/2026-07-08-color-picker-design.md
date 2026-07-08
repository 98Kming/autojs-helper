# 取色功能设计规格

## 概述

为 ImageModule 新增取色功能：在预览图上点击采样，记录坐标和颜色值到列表，支持选中复制。

全前端实现，不涉及后端和 Python API 变更。

## 功能入口

右侧功能栏新增按钮 `🎨 取色`，与截图、裁剪、灰度化等并列。

```typescript
{ key: 'color-picker', label: '取色', icon: '🎨' }
```

选中后进入取色模式，入口行为与其他功能一致。

## 交互流程

### 取色交互

1. 进入取色模式后，预览区保留放大镜功能不变（实时显示像素坐标和颜色）
2. 点击预览区图片 → 以当前光标在**原图**上的像素坐标为准，采样该点颜色 → 追加一条采样记录
3. 坐标转换复用已有的 `getImageCoords` 逻辑（处理缩放和平移后的原图坐标映射）
4. 颜色读取复用放大镜已有的 `sourceCanvas.getImageData(px, py, 1, 1).data` → RGB → Hex → 十进制整数

### 采样列表

展示在右侧参数区，采用**文本域风格**，`user-select: text` 支持原生鼠标拖选 + Ctrl+C：

```
■  #1  (120, 340)  #FF8800  16744448
■  #2  (561, 200)  #3366FF  3368447
```

每行结构：色块（inline-block, CSS background 渲染） + 空格 + 纯文本（单行，不换行）

```
■  #1  (120, 340)  #FF8800  16744448
```

- 色块区域 `user-select: none`，不干扰文本选中
- 文本部分可自由选中，支持原生复制体验

颜色转换公式（RGB → 十进制整数，与 AutoJS `color` 函数一致）：

```
intValue = (r << 16) | (g << 8) | b
```

反向验证：`0xFF8800` → `(255 << 16) | (136 << 8) | 0` = `16744448`

### 操作

| 操作 | 触发方式 |
|------|----------|
| 复制单行/多行 | 鼠标拖选文本 → Ctrl+C |
| 复制全部 | 列表顶部"复制全部"按钮 |
| 清空全部 | 列表顶部"清空全部"按钮 |

"复制全部"格式化内容示例：

```
#1  (120, 340)  #FF8800  16744448
#2  (561, 200)  #3366FF  3368447
```

## 参数区变化

当前 params-area 在取色功能下不再显示参数输入和执行按钮。改为：

```
┌─────────────────────────────┐
│  [清空全部]  [复制全部]       │
│                             │
│  ■  #1  (120, 340)  #FF8800 │
│      16744448               │
│  ■  #2  (561, 200)  #3366FF │
│      3368447                │
│  ...                        │
│  (列表区域可滚动)             │
└─────────────────────────────┘
```

切出取色功能后恢复原来的参数区域。

## 状态结构

```typescript
interface ColorSample {
  id: number     // 自增序号
  x: number      // 原图像素坐标 x
  y: number      // 原图像素坐标 y
  hex: string    // #FF8800 格式
  intValue: number // 十进制整数（如 16744448）
  rgb: [number, number, number] // [R, G, B]
}
```

## 边界情况

| 场景 | 行为 |
|------|------|
| 未选中图片时进入取色 | 参数区提示"请先选择一张图片" |
| 缩放/平移后点击 | 坐标基于原图像素（图像变换已由 getImageCoords 处理） |
| 切换图片 | 不自动清空列表 |
| 切换功能 | 不自动清空列表 |
| 清空全部 | 确认？→ 清空 samples 数组 |
| 列表过长 | 列表容器 overflow-y: auto，固定最大高度 |
| 点击图片外区域 | 不下发采样（放大镜 mouseOnImage 为 false 时不记录） |

## 修改清单

### 1. ImageModule.vue

- `functions` 数组新增 `{ key: 'color-picker', label: '取色', icon: '🎨' }`
- `params-area` 内新增 `<template v-if="activeFn === 'color-picker'">` 块
  - 无图片时显示提示文字
  - 有图片时显示操作按钮 + 采样列表
- `params` 新增 `colorPicker` 段（仅用于文件名占位，实际不需）
- `samples` 响应式数组：`reactive<ColorSample[]>([])`
- 取色模式下，点击图片事件 → 复用 `cursorPixel` → `createSample()`
- `createSample()`: 从 `sourceCanvas` 取色 → push 到 `samples`
- `copyAllSamples()`: 遍历 samples 生成格式化文本 → `navigator.clipboard.writeText()`
- `clearSamples()`: `samples.length = 0`
- 切换到取色模式时如果已有 `selectedImage`，更新提示状态
- exec-area 在取色模式下隐藏执行按钮

## 不变的部分

- 放大镜逻辑不变，取色模式下照常工作
- 后端 API 无变化
- 已有功能（截图/裁剪/灰度化/阈值化/二值化/识图）行为不变
- 粘贴、拖拽上传等生命周期逻辑不变
- 右键菜单、批量操作不变
