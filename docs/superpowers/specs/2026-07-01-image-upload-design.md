# 图片上传功能设计

## 概述

为 ImageModule.vue 增加三种上传图片入口：原生文件对话框选择、拖拽导入、剪贴板粘贴。后端新增两个 API 方法，前端接入实时列表数据。

## 交互入口

### 上传按钮（原生对话框）

- 图片列表 header 右侧添加 `el-button size="small"` 上传按钮
- 点击 → 调 `api.import_images()` → 后端弹出原生文件选择对话框（多选、过滤图片格式）
- 后端将选中文件复制到 `image_dir`，返回成功/失败列表
- 前端刷新图片列表

### 拖拽上传

- `.list-items` 区域添加 `dragover`/`dragleave`/`drop` 事件
- 拖拽悬停时显示浅色虚线框 + "拖拽图片到此处" 提示浮层
- 放下时从 `dataTransfer.files` 过滤出图片文件
- 逐个用 FileReader 读取为 base64 → 调 `api.save_image(filename, data_base64)`
- 完成后刷新列表，`ElMessage.success` 提示

### 剪贴板粘贴上传

- `onMounted` 注册 `document.addEventListener('paste', handler)`
- 在 `onBeforeUnmount` 中移除
- paste handler 遍历 `clipboardData.items`，找 `type.startsWith('image/')`
- 用 FileReader 读取为 base64 → 调 `api.save_image(filename, data_base64)`
- 文件名规则：`clipboard_YYYYMMDD_HHmmss.png`
- 完成后刷新列表，`ElMessage.success` 提示

## 后端 API

### `import_images()`

```
ImageAPI.import_images() -> dict
```

- 弹出原生文件选择对话框（pywebview `create_file_dialog(OPEN_DIALOG)`，多选）
- 过滤图片扩展名（png/jpg/jpeg/bmp/gif/webp）
- 复制选中文件到 `image_dir`，同名自动重命名为 `basename_N.ext`
- 返回：`{"success": True, "imported": ["f1.png", ...], "failed": [...]}`

### `save_image(filename, data_base64)`

```
ImageAPI.save_image(filename: str, data_base64: str) -> dict
```

- 解码 base64 数据，写入 `image_dir/filename`
- 同名自动重命名为 `basename_N.ext`
- 验证解码后为有效图片（可选）
- 返回：`{"success": True, "id": "filename.png"}`

### 列表数据实时化

- `onMounted` 改为调 `api.list_images()` 获取真实数据（降级：调用失败则保留 mock）
- 上传/删除/下载操作后刷新列表

## 数据结构

```ts
interface ImportResult {
  success: boolean
  imported: string[]
  failed: { file: string; reason: string }[]
}
```

## 异常处理

- 原生对话框取消 → 静默返回，不提示
- 拖拽非图片文件 → 跳过该文件，不报错
- 粘贴非图片内容 → 忽略 paste 事件
- 同名文件 → 自动重命名，不覆盖
- save_image base64 解码失败 → 返回失败信息
- list_images 失败 → 保留当前列表（不覆盖）

## 不变动的部分

- 预览区（中栏、右栏）不做任何修改
- 不新增组件文件
- 不修改 WorkArea.vue 或任何其他组件
- 批量操作栏逻辑不变
