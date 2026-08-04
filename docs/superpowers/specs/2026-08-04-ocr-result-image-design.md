# OCR 识别结果与原图一致性设计

## 概述

解决已上线 OCR 功能的体验缺陷：前端展示的截图是历史图片，OCR 识别的是设备**当前实时屏幕**，画面变化时用户基于旧截图圈选的区域与识别结果对不上。

核心方案：设备端 `/ocr` 返回**识别所用截图**（识别结果 bounds 与该截图绝对对应），前端以该截图作为结果底图；圈选底图实时化（切换 OCR 功能时自动截图 + 面板选择底图设备）。

## 设备端 `/ocr`（autojs-server.js）

`handleOcr` 识别完成后不直接 recycle 截图，改为：

```js
// 识别完成后（成功路径）
var jpgBytes = images.toBytes(img, "jpg", 85);
var b64 = java.util.Base64.getEncoder().encodeToString(jpgBytes);
sendJson(outputStream, 200, {
    success: true,
    texts: texts,
    image_base64: b64,
    image_width: img.getWidth(),
    image_height: img.getHeight(),
    error: null
});
img.recycle();
```

- 响应新增字段：`image_base64`（识别所用截图的 JPEG base64）、`image_width`、`image_height`
- 失败路径（截图权限/识别异常）`image_base64` 为 null，结构不变
- 注意 `java.util.Base64` 与截图权限降级路径不变

## Python 透传

- `app/script_api.py` `ocr_on_device` 返回加：`image_base64: resp.get("image_base64")`、`image_width: resp.get("image_width")`、`image_height: resp.get("image_height")`
- `autojs_mcp.py` `ocr` tool 返回同样三字段（AI 客户端可直接查看截图）
- `frontend/src/pywebview.d.ts` 类型声明更新
- `app/connection.py`、`main.py` 不变（JSON 原样透传）

## 前端（ImageModule.vue）

### 底图设备选择

OCR 参数面板新增「底图设备」`el-select`：

- 选项 = 当前勾选的设备（`deviceSelectedIds`），默认第一台勾选
- 勾选设备变化时同步更新选项；若当前选择不在选项内则重置为第一台
- 状态：`params.ocr.baseDeviceId: string`（默认 ''）

### 圈选底图实时化

切换 `activeFn === 'ocr'` 时：自动对**底图设备**（下拉选中那台）实时截图 → 保存到图片库（复用 `save_image`，文件名 `ocr_<设备名前8位>_<时间戳>.jpg`）→ 设为当前显示图。截图失败（设备离线等）静默跳过，不打断用户。

### 执行后底图替换

`executeOcr` 成功后（结果映射阶段）：

- 若返回 `image_base64`：保存到图片库 → 设为当前显示图（底图 = 设备端识别时刻的那张截图）→ 结果叠加框与此图完全一致
- 若 `image_base64` 为 null（识别失败）：保持当前图，仅显示文本列表

### 结果叠加

现有 `drawOcrResultOverlay` 不变（bounds 已是屏幕绝对坐标，底图即识别截图，坐标系天然一致）。

## 测试

- 设备端：无自动化环境，真机验证 `image_base64` 返回与尺寸
- `tests/test_api.py`：mock `/ocr` 成功响应补 `image_base64`/`image_width`/`image_height` 字段（现有断言不受影响）
- `tests/test_script_api.py`：mock `/ocr` 响应补字段；`test_ocr_on_device_success` 断言 `image_base64` 透传
- `tests/test_mcp.py`：`test_ocr_tool_success` 断言返回含 `image_base64`
- 前端 `ImageModule.test.ts`：OCR 执行后底图替换逻辑（mock `image_base64` 返回，断言保存/显示调用）——评估可行性后补充

## 影响范围

- `autojs-server.js`（handleOcr 成功路径 +~10 行）
- `app/script_api.py`（返回结构 +3 字段）
- `autojs_mcp.py`（返回结构 +3 字段）
- `frontend/src/pywebview.d.ts`（类型 +3 字段）
- `frontend/src/components/ImageModule.vue`（底图设备下拉 + 切换自动截图 + 执行后替换底图）
- `tests/test_api.py` / `tests/test_script_api.py` / `tests/test_mcp.py` / `ImageModule.test.ts`
