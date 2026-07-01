# 图片列表批量操作设计

## 概述

为 ImageModule.vue 左栏图片列表添加多选、全选、批量删除和批量下载功能。

## 交互

### 列表多选

- 每项左侧加 `el-checkbox`，点击 checkbox `@click.stop`，不影响预览选中
- header 右侧加全选 checkbox，checked = 所有项已选 → 点一次全选/取消全选
- 选中数量由 `Set<string>` 跟踪

### 批量操作栏

- 选中 ≥ 1 张时列表底部滑入操作栏
- 选中 0 张时隐藏
- 操作栏样式与设备面板 `BatchActions.vue` 风格一致

### 删除流程

1. 点击"删除" → `ElMessageBox.confirm("确定删除选中的 N 张图片？")`
2. 确认 → `api.delete_images(ids)` → 后端删除文件 → 返回剩余列表
3. 前端更新列表、清空 `selectedIds`
4. 如果当前预览的图片被删除，预览区域置空

### 下载流程

1. 点击"下载" → `api.download_images(ids)` → 后端返回文件路径列表
2. 前端调用 `window.pywebview.api.save_files_dialog(target_dir?)` → 弹出原生目录选择对话框
3. 用户选择目标目录 → 调用 `api.copy_images(ids, target_dir)`
   - 或：后端在 `download_images` 中直接弹出目录对话框并复制文件（单次调用）
4. 成功后 `ElMessage.success` 提示

## 数据结构

```ts
interface ImageItem {
  id: string
  name: string
  time: string
  width: number
  height: number
  dataUrl: string
}
```

## 新增状态

```ts
const selectedIds = reactive(new Set<string>())
const selectAll = computed({
  get: () => images.length > 0 && selectedIds.size === images.length,
  set: (val: boolean) => { /* 全选/取消全选 */ }
})
const batchVisible = computed(() => selectedIds.size > 0)
```

## 后端接口

| 接口 | 说明 |
|------|------|
| `api.list_images()` | 返回 ImageItem[] |
| `api.delete_images(ids: str[])` | 删除文件，返回剩余列表 |
| `api.download_images(ids: str[])` | 弹出目录对话框，复制文件到目标位置，返回成功/失败 |

下载方式选择后端一次性处理（弹出对话框 + 复制文件），避免前端导 multi-step 流程。

## 异常处理

- 删除：部分文件删除失败时弹 warning，展示失败的文件名
- 下载：目录选择取消时静默返回，用户取消不属于错误
- 空列表：全选 checkbox 不可见
- 跨选+删除后预览清零：当前 preview 的图片被删除则 `selectedImage = null`

## 不变动的部分

- 图片预览区（中栏、右栏）不做任何修改
- 不新增组件文件，全部内联在 ImageModule.vue
- 不修改 WorkArea.vue 或任何其他组件
