# 传输文件/照片覆盖选项 设计文档

日期：2026-08-20

## 背景与目标

PC→设备文件传输（`FileTransferAPI.upload_files`）与图片发送（`send_image_to_device`）当前行为：**设备端同名文件自动改名**（`test.png` → `test_1.png` → `test_2.png`），永不覆盖（autojs-server.js `handleUpload` 的 while 循环）。

**目标：** 传输时提供"覆盖同名文件"选项，勾选则直接覆盖，不勾选维持自动改名。用户选择按传输类型分开记忆。

## 需求确认

- 选项形态：传输前弹窗内嵌 checkbox + 记忆（下次默认带入）
- 默认值：不勾选（维持现状自动改名，不丢数据）
- 记忆粒度：文件传输与照片发送分开记忆
- 选项作用域：一次弹窗决定，整个传输批次生效

## 设计

### 1. 设备端 autojs-server.js（覆盖判定所在）

`handleUpload` 解析新增 query 参数 `overwrite`（值为 `1`/`true` 视为真）：

- **非覆盖模式：完全不动**，维持自动改名 while 循环
- **覆盖模式：临时文件 + 原子替换**
  - 写 `finalName + ".tmp"`，全部写入成功且字节数一致后 `renameTo(finalName)` 覆盖
  - 原因：`FileOutputStream` 直接打开同名文件会**立即截断**，中途失败（socket 超时等）原文件已损坏；tmp + rename 保证失败时原文件完好
- 覆盖模式失败/上传不完整：删除 tmp 文件，不碰原文件（非覆盖模式保持现有 `target.delete()` 清理逻辑）

### 2. PC 侧透传链（4 处，均 `overwrite: bool = False` 默认不覆盖，向后兼容）

| 文件 | 方法 | 改动 |
|---|---|---|
| app/connection.py:292 | `upload_file(target_dir, filename, data, timeout=60.0, overwrite=False)` | 仅当 True 时 URL 追加 `&overwrite=1` |
| app/script_api.py:297 | `send_image_to_device(..., overwrite=False)` | 透传给 `conn.upload_file` |
| app/file_api.py:60 | `upload_files(device_id, target_dir, overwrite=False)` | 逐个文件透传给 `conn.upload_file` |
| main.py:155-162 | `_RootAPI.upload_files` / `send_image_to_device` | 参数透传 |

### 3. 前端：弹窗改造 + settings 记忆

**弹窗改造（DeviceDetail.vue `handleUploadFiles` / ImageModule.vue `sendImagesToDevices`）：**

- `ElMessageBox.prompt` 的内置 input 不支持附加控件，改用 `ElMessageBox` 自定义 message（VNode）：目录输入框 + "覆盖同名文件" checkbox，外观与现有弹窗一致
- 弹窗确认后返回 `{ targetDir, overwrite }`

**记忆读写（复用现有 settings API）：**

- 打开弹窗前 `api.get_remembered_path(key)` 读记忆作 checkbox 默认值；无记忆默认不勾选
- 确认后 `api.set_remembered_path(key, overwrite ? '1' : '0')`（失败不阻塞传输）
- 注意：`get_remembered_path`/`set_remembered_path` 是通用 key-value 存储（键名不限路径），直接复用
- key 分开记忆：`file-upload-overwrite`（文件）、`image-send-overwrite`（照片）
- 调用链透传：`api.upload_files(device_id, targetDir, overwrite)` / `api.send_image_to_device(device_id, imgId, targetDir, overwrite)`
- pywebview.d.ts 更新两个方法的签名

### 4. 错误处理

- 覆盖模式上传中断：tmp 残留可被清理，原文件完好
- 覆盖模式 rename 失败：返回 error，原文件完好
- 记忆读写失败：不阻塞传输流程（与路径记忆一致）

## 测试

### 后端（按项目规则从 `_RootAPI` 入口打进去）

- `tests/test_root_api.py`：`upload_files` / `send_image_to_device` 的 overwrite 参数透传（默认 False 不追加；True 时 mock `connection.upload_file` 收到 `overwrite=True`）
- `tests/test_script_api.py` / `tests/test_file_api.py`：如有独立层测试，同步补透传断言

### 设备端 JS

无单测设施，真实设备验证三条路径：覆盖成功、不覆盖自动改名、覆盖中途失败原文件保留

### 前端

- DeviceDetail.test.ts / ImageModule.test.ts：mock 记忆读写；覆盖 checkbox 默认值（无记忆 → 不勾选，有记忆 → 按记忆）；确认后 `set_remembered_path` 写入正确值；透传 overwrite 参数正确

## 不做的事（YAGNI）

- 不做"每个文件冲突时逐个询问"——批次一次决定
- 不做"覆盖前二次确认"——checkbox 本身即确认
- 不做全局设置页开关
- 不改非覆盖模式的设备端逻辑（tmp+rename 仅覆盖模式使用）
