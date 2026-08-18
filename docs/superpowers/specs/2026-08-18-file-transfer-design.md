# PC→设备任意文件传输 设计文档

日期：2026-08-18

## 背景与目标

autojs-helper 现有 `send_image_to_device` 只能从图片库传图片（走 ImageAPI 的 dataUrl，本质仅支持图片）。需求是支持把 **PC 本地任意文件**（脚本、APK、配置等）传输到设备。

- 方向：仅 PC → 设备
- 文件来源：PC 本地任意文件（系统文件选择对话框，多选）
- UI 入口：设备详情面板（DeviceDetail.vue）
- 设备端 `POST /upload` 端点已支持任意文件二进制直传（含绝对路径校验、文件名防穿越、同名自动重名），**设备端零改动**

## 架构

```
DeviceDetail.vue → window.pywebview.api.upload_files(device_id, target_dir)
  → _RootAPI.upload_files（转发层）
    → FileTransferAPI.upload_files
      → webview.create_file_dialog（多选，无类型限制，tkinter fallback）
      → DeviceConnection.upload_file(target_dir, basename, data)（复用现有）
        → POST /upload（设备端已有）
```

## 组件设计

### 1. `app/file_api.py` — FileTransferAPI

```python
class FileTransferAPI:
    """PC→设备任意文件传输 API"""

    def __init__(self, script_api: ScriptAPI):
        # 依赖注入 ScriptAPI，通过 script_api.get_connection(device_id) 拿连接，
        # 不重复维护连接注册（连接只由 connect_device 注册一份）
        self._script = script_api

    def upload_files(self, device_id: str, target_dir: str) -> dict:
        # 1. get_connection 校验设备在线，不在线抛 ValueError
        # 2. 校验 target_dir 非空；绝对路径前缀校验依赖设备端（已有）
        # 3. webview.create_file_dialog(OPEN, allow_multiple=True, file_types=None)
        #    + tkinter fallback（沿用 ImageAPI.import_images 模式）
        #    取消 → {"success": False, "cancelled": True}
        # 4. 逐文件：os.path.basename(fpath) → 读 bytes → conn.upload_file(target_dir, name, data)
        #    单文件失败不中断，汇总到 results
        # 返回 {"success", "cancelled", "reason", "results": [{"name", "size", "path", "error"}]}
```

要点：

- 对话框无 file_types 限制，即任意文件
- 文件整体读入内存一次性上传，与现有 `send_image_to_device` 链路一致，不做分块流式（保持最小改动）
- 设备端已校验：dir 必须绝对路径、name 防穿越（`/` 与 `..`）、同名自动重名 `test.js → test_1.js`；PC 端只需非空校验
- pywebview 5 的 js_api 调用默认在后台线程执行，大文件上传不阻塞 UI

### 2. `app/script_api.py` — 新增公开方法

```python
def get_connection(self, device_id: str) -> DeviceConnection | None:
    """返回设备连接，不存在时返回 None"""
    return self._connections.get(device_id)
```

### 3. `main.py` — _RootAPI 转发

- `__init__` 中新增 `self._file = FileTransferAPI(self._script)`
- 转发方法：

```python
def upload_files(self, device_id: str, target_dir: str) -> dict:
    return self._file.upload_files(device_id, target_dir)
```

### 4. 前端 `frontend/src/components/DeviceDetail.vue`

- 在线状态下新增"传输文件"按钮（与"断开"等按钮并排）
- 点击 → `ElMessageBox.prompt` 输入设备端目标目录，默认值 `/sdcard/Download`，校验以 `/` 开头且非空
- 调 `api.upload_files(device_id, target_dir)`，按钮进入 loading 态
- 结果展示：`ElMessage` 提示"成功 N 个，失败 M 个"；失败明细逐条列出（文件名 + 原因）；成功项提示设备端保存路径
- 取消选择对话框 → 静默返回，不提示

### 5. `frontend/src/pywebview.d.ts` — 类型声明

```ts
upload_files: (device_id: string, target_dir: string) => Promise<{
  success: boolean; cancelled: boolean; reason?: string | null;
  results?: { name: string; size: number; path: string | null; error: string | null }[]
}>
```

## 测试（遵守项目规则：从调用入口层打）

### `tests/test_file_api.py`

mock `webview.create_file_dialog` 与 `DeviceConnection.upload_file`，测 FileTransferAPI：

- 成功：多文件全部上传成功，返回 results 含 name/size/path
- 部分失败：某个文件上传失败不影响其余文件，success=false，results 含 error
- 取消：对话框返回 None → `cancelled: true`
- 设备不在线：`ValueError`
- target_dir 为空：返回 reason 错误

### `tests/test_root_api.py`

- mock FileTransferAPI，验证 `_RootAPI.upload_files` 参数透传与返回值透传（入口层转发测试）

## 不做的事（YAGNI）

- 不做 设备→PC 下载
- 不做分块流式传输与进度条（文件整体上传，UI loading 态即可）
- 不做设备端文件列表浏览
- 不合并 `send_image_to_device`（图片库语义保留）
