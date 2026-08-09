# OCR 图片识别模式设计（变更记录）

## 变更背景

2026-08-04 用户指示：OCR 识别改为**对当前选中图片识别**，不再截取实时屏幕。识别对象就是图片库中用户当前查看的图片，彻底消除"画面变化导致识别结果与展示不一致"的问题。

## 方案（替代原"识别原图返回"方案）

设备端 `/ocr` 支持可选 `image` 参数（base64）：

- **有 `image`**：解码后对**这张图片**识别（不截屏），`bounds` 为相对图片的坐标；响应 `image_base64` 为 null（前端已有原图，无需返回）
- **无 `image`**：保持截屏识别（MCP 场景继续用），响应含 `image_base64`/`image_width`/`image_height`（识别所用截图）

## 改动清单

### 设备端（autojs-server.js handleOcr）

- body 新增可选 `image`（base64）。有 image 时 `images.fromBase64(image)` 解码失败返回 500 "图片解码失败"；无 image 时走现有截屏降级流程
- region 缺省时 w/h 用图片自身尺寸（`img.getWidth()/getHeight()`），截屏与图片模式一致
- 三路降级识别逻辑不变
- 成功响应：截屏模式返回 image_base64 三字段；图片模式返回 null 三字段

### Python 链路

- `DeviceConnection.ocr(region=None, image_base64=None, timeout=30.0)`：有 image_base64 时 body 加 `"image"` 字段
- `ScriptAPI.ocr_on_device(device_id, region=None, image_base64=None, timeout=30.0)`：透传
- `_RootAPI.ocr_on_device(device_id, region=None, image_base64=None)`：透传
- MCP `ocr` tool 不变（截屏模式）

### 前端（ImageModule.vue）

- **删除**：切换 OCR 自动截图（`autoCaptureOcrBase` + activeFn watch 调用）、执行后底图替换（`saveOcrBaseImage` + `isReplacingOcrBase` 标志）、「底图设备」下拉（模板 + `baseDeviceId` + `ocrBaseDeviceOptions` + watch）
- `executeOcr`：取当前选中图片（`selectedImage`）的 dataUrl → 提取 base64 → 传给 `ocr_on_device(device_id, region, b64)`；无选中图片时提示"请先选择一张图片"
- `watch(selectedId)` 恢复原行为（切换图片清空 OCR 结果——切换图片即切换识别对象，清空合理）
- `params.ocr` 恢复 `{ x, y, width, height, regionEnabled }`
- `pywebview.d.ts`：`ocr_on_device` 加第三个参数 `image_base64?: string | null`

### 测试

- `tests/test_api.py`：`DeviceConnection.ocr` 传 image_base64 时请求体含 `"image"` 字段的断言
- `tests/test_script_api.py`：`ocr_on_device` image_base64 透传断言；mock `/ocr` 请求体断言兼容 image 字段
- `tests/test_mcp.py`：不变（截屏模式）
- 前端测试：删除底图下拉测试；执行测试改为断言 `ocr_on_device` 收到当前图的 base64；结果列表测试保留

## 影响范围

- `autojs-server.js`、`app/connection.py`、`app/script_api.py`、`main.py`、`frontend/src/pywebview.d.ts`、`frontend/src/components/ImageModule.vue`、`frontend/src/components/ImageModule.test.ts`、`tests/test_api.py`、`tests/test_script_api.py`
