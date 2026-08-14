# 发送图片到设备设计

## 概述

图片列表新增「发送图片到设备」功能：把图片库中的图片推送到 Android 设备存储，供设备端脚本 `images.read(path)` 本地引用，不依赖 PC 在线。

已确认的需求决策：

| 决策点 | 选择 |
|---|---|
| 核心行为 | 推送文件到设备存储 |
| 传输通道 | 设备端新增 `POST /upload` 端点，二进制直传（需重新部署设备端） |
| 目标目录 | 发送时自定义（弹窗输入） |
| 同名处理 | 设备端自动重名（`xxx_1.png`） |
| 目标设备 | 沿用设备面板已勾选的设备（与识图/OCR 一致） |

## 设备端 /upload 端点（autojs-server.js）

### 协议

```
POST /upload?dir=%2Fsdcard%2FAutoJS6%2Fimages&name=test.png HTTP/1.1
Content-Type: application/octet-stream
Content-Length: <图片字节数>

<原始二进制 body>
```

- `dir`：目标目录（绝对路径，URL 编码，支持中文）
- `name`：文件名（URL 编码）
- body：原始图片字节，不做 base64

响应：

```json
{"success": true, "path": "/sdcard/AutoJS6/images/test.png"}
{"success": false, "error": "..."}
```

### 连接处理重构（关键）

现有 `handleConnection` 用 `BufferedReader` 读请求头和请求体。**BufferedReader 会预缓冲，二进制 body 的字节会被读进缓冲区损坏**，因此上传端点必须直接从 `InputStream` 读原始字节。

重构方案：

1. 请求行 + 请求头改为从 `InputStream` 手动逐行读（读 `\r\n` 直到空行），不再包 `BufferedReader`
2. 读头完成后按路由分发：
   - `/upload` → 直接 `InputStream.read` 循环读满 `contentLength` 字节（字节数组）
   - 其他端点 → 同样从 `InputStream` 读满 `contentLength` 字节，`new String(bytes, "UTF-8")` 转字符串后走现有 `JSON.parse` 逻辑（原 `readBody` 的字符读取方式随 BufferedReader 一并移除）

### 写入逻辑

1. 用 `decodeURIComponent` 解码 `dir`/`name`（Rhino 支持 JS 标准函数）
2. 校验 `dir` 为绝对路径（以 `/` 开头）、`name` 不含 `/`、`..`（防路径穿越）
3. 目录不存在时 `java.io.File.mkdirs()` 递归创建
4. 同名自动重名：`test.png` → `test_1.png` → `test_2.png`（检查 `java.io.File.exists()`）
5. 用 `java.io.FileOutputStream` 分块写入（一次 `read` 到 64KB 缓冲区循环写）
6. 写完后校验字节数 == contentLength，返回 `{"success": true, "path": ...}`
7. 异常返回 `{"success": false, "error": e.message}`

## Python 链路（三层透传）

### app/connection.py — DeviceConnection.upload_file()

```python
def upload_file(self, target_dir: str, filename: str, data: bytes,
                timeout: float = 60.0) -> dict:
```

- `urllib.parse.quote` 编码 `target_dir`/`filename` 拼到 query string
- `urllib.request.Request` POST，body 为原始字节，`Content-Type: application/octet-stream`
- 超时 60 秒（大图传输）
- HTTPError/URLError → `ConnectionError`（沿用现有模式）
- 返回 `{"success": true, "path": ...}` 或 `{"success": false, "error": ...}`

### app/script_api.py — ScriptAPI.send_image_to_device()

```python
def send_image_to_device(self, device_id: str, img_id: str, target_dir: str,
                         image_api: ImageAPI | None = None) -> dict:
```

- 设备不在线 → `ValueError`（与 `find_image_on_device` 一致）
- 缺 `image_api` → 返回失败
- 从 `image_api.get_image_data(img_id)` 取 dataUrl，提取 base64 解码为原始字节（注意：现有 `get_image_data` 返回 base64 dataUrl，需 `base64.b64decode` 还原字节）
- 调 `conn.upload_file(target_dir, img_name, raw_bytes)`（文件名用图片库中的文件名，即 img_id）
- 返回 `{"device_id", "success", "path", "error"}`

### main.py — _RootAPI.send_image_to_device()

```python
def send_image_to_device(self, device_id: str, img_id: str, target_dir: str) -> dict:
    return self._script.send_image_to_device(device_id, img_id, target_dir, image_api=self._image)
```

转发层回归重点（项目测试规则）。

### frontend/src/pywebview.d.ts

`send_image_to_device(device_id: string, img_id: string, target_dir: string)` 签名补充。

## 前端（ImageModule.vue）

### 入口

- 右键菜单新增「发送到设备」项（置于「下载」之后，`ctxSendToDevice`）
- 批量操作栏新增「发送到设备」按钮（勾选后出现，`batchSendToDevice`）

### 交互流程

1. 校验勾选设备（`deviceSelectedIds`），未勾选 → `ElMessage.warning('请先在设备面板中勾选设备')`
2. `ElMessageBox.prompt` 输入目标目录，默认值 `/sdcard/AutoJS6/images`
3. 校验目录：以 `/` 开头的绝对路径，否则警告并中止
4. 图片 × 设备并行发送（`Promise.all`，与识图一致）
5. 汇总结果：成功 → `ElMessage.success('已发送 N 张到 M 台设备')`；失败逐设备提示（设备 ID 前 8 位 + 错误原因，风格与截图失败一致）

批量/右键共用同一发送函数 `sendImagesToDevices(ids: string[])`，入参为图片 ID 列表。

## 测试

按项目测试规则从入口层打进去：

1. **tests/test_api.py**（DeviceConnection 层）：`upload_file` 成功时请求行包含编码后的 `dir`/`name` query、body 为原始字节；服务器返回 path 正确解析
2. **tests/test_script_api.py**：`send_image_to_device` 透传正确（mock connection 断言收到 `(target_dir, filename, bytes)`）；设备不在线、图片不存在、image_api 缺失各返回失败
3. **tests/test_root_api.py**（转发层回归重点）：`_RootAPI.send_image_to_device` 正确转发到 ScriptAPI，参数（device_id、img_id、target_dir）逐项断言

设备端 JS 二进制写入逻辑无自动化测试框架，靠真机验收。

## 部署

1. 修改 [autojs-server.js](../../../autojs-server.js) 后按现有 `deploy_server.py` 流程重新部署设备端
2. 旧版设备端（无 /upload）→ 404 → `ConnectionError` → 前端显示失败原因「端点不存在」，提示重新部署
3. 更新 [docs/device-deploy.md](../../../docs/device-deploy.md) 端点说明

## 验收清单

1. pytest 全绿
2. 前端构建通过（`dist` 产出正常）
3. 真机验收（经用户确认后执行）：
   - 部署新版 autojs-server.js 到设备
   - 单张/多张图片发送到自定义目录（含中文目录名）
   - 同名文件自动重名（`xxx_1.png`）
   - 设备端脚本 `images.read(path)` 能读到发送的图片
   - 未勾选设备、设备离线、非法目录分别提示正确
