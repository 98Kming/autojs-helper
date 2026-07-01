# 图片列表改用 Element Plus el-table 组件

## 背景

图片列表当前使用手写 div + el-checkbox 实现，多选/全选/高亮靠自定义逻辑和 ~60 行 CSS 维护。改用 Element Plus 的 `el-table` 组件替换，统一风格、简化代码。

## 设计

### 布局调整

左栏（`.image-list`）宽度：**180px → 240px**，让文件名有更多显示空间。

### el-table 替代自定义列表

| 当前实现 | el-table 替代 |
|---------|--------------|
| 手写 `.list-item` + `@click=selectedId=img.id` | `highlight-current-row` + `@current-change` |
| `el-checkbox` × N + `selectedIds Set` + `toggleSelect()` | `type="selection"` 列 + `@selection-change` |
| `selectAll` computed（全选/取消全选） | el-table 表头 checkbox 内置 |
| `.item-name` / `.item-meta` div + CSS | 单列自定义 slot，两行布局 |
| 空列表无显示 | `<template #empty>` |
| 选中高亮样式 ~10 行 CSS | 主题自带 |

### 列设计（2 列）

1. **第 1 列**：`type="selection"`，勾选列，宽度自动
2. **第 2 列**（自定义渲染）：
   - 第 1 行：文件名，正常字号，不加图标，尽可能完整显示（不用 `ellipsis` 硬截断）
   - 第 2 行：`1920×1080 · 今天 14:30`，字号 10px，灰色
   - 超长文件名兜底：`el-tooltip` 悬浮显示全名

### 状态对接

- `selectedId` → `highlight-current-row` + `@current-change="onRowChange"`
- `selectedIds` → `@selection-change="onSelectionChange"`
- `selectedImage` 加载逻辑不变，仍由 `watch(selectedId)` 触发

### 批量操作栏

保持现有 `.batch-bar` 结构不变，底部的批量下载/删除按钮外观不变。

### 拖拽上传

保持现有的 `list-items-wrapper` + `.drag-overlay` 结构不变，el-table 放在其内部。

### CSS 清理

**删除**：`.list-item`、`.list-item:hover`、`.list-item.active`、`.item-row`、`.item-info`、`.item-name`、`.item-meta`、`.select-all-label`、`.list-items`

**修改**：`.image-list` width 180→240

**保留**：`.panel-header`、`.header-right`、`.count`、`.list-items-wrapper`、`.drag-overlay`、`.drag-hint`、`.batch-bar`、`.batch-slide-*`

### Script 清理

**删除**：`selectAll` computed、`toggleSelect()` 函数

**新增**：`onSelectionChange(rows: ImageItem[])`、`onRowChange(row: ImageItem | null)`

### 文件变更

只改一个文件：`frontend/src/components/ImageModule.vue`

## 不做的事

- 不改预览区、放大镜、功能栏
- 不改批量下载/删除的业务逻辑
- 不改拖拽/粘贴上传逻辑
- 不改后端 API
