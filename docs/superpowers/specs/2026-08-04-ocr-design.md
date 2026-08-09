# OCR 识别功能设计

## 概述

为 autojs-helper 增加 OCR 文字识别能力：调用设备端 AutoJS 的 OCR（三路降级：gmlkit → gml → AutoJS6 ocr），支持全屏识别与圈选区域识别。桌面工具 UI 与 MCP 服务两个入口同时提供。

## 实测发现（2026-08-04 真机探测）

通过 MCP `exec_code` 在在线设备上探测，结论直接影响设计：

1. **环境**：`gmlkit` 可用，`gml`/`ocr` 均不可用（版本号显示 6.6.7 但无 AutoJS6 ocr 模块）。三路降级代码是主路径，不是兜底。
2. **截图权限**：`captureScreen()` 首次调用报 `ScreenCapturer is not available`，调用 `images.requestScreenCapture()` 后成功。设备端需保留现有 find-image 的权限降级写法。
3. **gmlkit 返回组件树**：`gmlkit.ocr(img, 'zh')` 返回对象含 `text`（整区拼接文本）、`children`（文本块列表）。每个 child 有 `text`、`bounds`（left/top/right/bottom 像素坐标）、`confidence`（gmlkit 恒为 -1）。
4. **识别耗时**：秒级，可接受。

## 设备端 `/ocr` 端点（autojs-server.js）

### 协议

- `POST /ocr`，body：`{"region": {x, y, w, h} | null}`
- `region` 为 null / 缺省 → 全屏识别
- 响应统一 JSON：

```json
{
  "success": true,
  "texts": [
    { "text": "...", "confidence": 0.98, "bounds": {"left": 100, "top": 200, "right": 300, "bottom": 260} }
  ],
  "error": null
}
```

- `bounds` 为**屏幕绝对坐标**（约定见下）；无位置信息时为 null
- `confidence` 无置信度时为 null（gmlkit 的 -1 归一化为 null）
- 失败：`{"success": false, "texts": [], "error": "..."}`，HTTP 500

### 处理流程

1. 截图：与 `handleFindImage` 相同——`captureScreen()` 失败则 `images.requestScreenCapture()` 重试，仍失败返回 500
2. 计算识别区域：region 缺省时用截图像素尺寸 `(0, 0, w, h)`
3. 三路降级识别（任一成功即停止）：
   - **gmlkit**：`images.clip(img, x, y, w, h)` 裁剪 → `gmlkit.ocr(clip, 'zh')` → 遍历 `children` 输出文本块；children 为空时退回 `root.text` 单块
   - **gml**：`gml.ocr(img, [x, y, w, h])` → 数组元素输出文本块（结构未知，按 `{text}` 容错处理）
   - **AutoJS6 ocr**：`ocr.recognizeText(img, region ? {region: [x, y, w, h]} : undefined)` → 遍历 OCRResult 数组（text / confidence / bounds）
4. 每路包 try/catch，失败静默降级到下一路

### 坐标归一化约定

- **统一返回屏幕绝对坐标**
- gmlkit 路径：`images.clip` 裁剪后 children 的 bounds 是相对裁剪图的坐标，输出时加回裁剪偏移 `(x, y)`
- AutoJS6 路径：region 模式下 bounds 为原图（屏幕）坐标，无需偏移；未传 region 时同样如此
- PC 端 / 前端 / MCP 拿到的都是绝对坐标，无需二次换算

## Python 链路

### app/connection.py — DeviceConnection.ocr()

```python
def ocr(self, region: dict | None = None, timeout: float = 30.0) -> dict:
    """POST /ocr 识别屏幕文字
    Returns: {"success": true, "texts": [...], "error": null}
    Raises: ConnectionError
    """
```

与 `find_image` 同模式：HTTPError 时解析 body 的 `error` 字段。

### app/script_api.py — ScriptAPI.ocr_on_device()

```python
def ocr_on_device(self, device_id: str, region: dict | None = None, timeout: float = 30.0) -> dict:
    """返回 {"device_id", "success", "texts", "error"}"""
```

与 `find_image_on_device` 同模式（不需要 image_api 读图，比它简单）。设备不在线抛 ValueError；ConnectionError 转错误 dict。

### main.py — _RootAPI.ocr_on_device()

```python
def ocr_on_device(self, device_id: str, region: dict | None = None) -> dict:
    return self._script.ocr_on_device(device_id, region)
```

### autojs_mcp.py — MCP tool

```python
@server.tool(description="识别设备屏幕上的文字，可指定识别区域")
def ocr(device_name: str, region: dict | None = None) -> dict:
    """识别设备屏幕上的文字
    Args:
        device_name: 设备名称
        region: 可选识别区域 {x, y, w, h}，不传则识别全屏
    """
```

返回 `{"success": bool, "texts": [...], "error": str | null}`；ValueError / ConnectionError 分支与 find_image tool 完全一致。

## 前端（ImageModule.vue + pywebview.d.ts）

### 功能入口

`functions` 数组新增 `{key: 'ocr', label: 'OCR识别', icon: '🔤'}`。

### 圈选区域（复用裁剪交互）

现有裁剪 overlay（canvas 拖拽 + 坐标输入联动）直接绑定 `params.crop`。改为**泛化复用**：

- 事件处理与 overlay 绘制按当前功能取目标参数对象：`regionTarget = computed(() => activeFn === 'crop' ? params.crop : params.ocr)`
- overlay 显示条件从 `activeFn === 'crop'` 扩展为 `activeFn === 'crop' || activeFn === 'ocr'`
- OCR 参数模型：`params.ocr = { x: 0, y: 0, w: 100, h: 100, regionEnabled: false }`
  - 默认 `regionEnabled=false` → 全屏识别（不传 region）
  - 图上拖拽圈选 → 自动置 `regionEnabled=true` 并填入坐标
  - 面板显示 X/Y/宽度/高度输入框（与裁剪一致）+「全屏识别」checkbox

### 执行

多设备并行调 `api.ocr_on_device(device_id, region)`，结果存入 `ocrResults`（结构与 `recognizeResults` 类似：按设备分组，texts / error）。

### 结果展示

- 右栏结果列表（复用 `recognize-results` 样式）：每设备一组，列出 text + confidence + 位置
- 预览图叠加：有 `bounds` 的文本块在预览图上画半透明框 + 文本标签（新增 `ocr-overlay` canvas，坐标换算复用 `getImageCoords` 的逆运算）；无 bounds 的块只出现在文本列表

### 类型声明

pywebview.d.ts 新增 `ocr_on_device(device_id: string, region?: {x,y,w,h} | null)` 签名。

## 测试

按项目测试规则从入口层打进去，mock 方式与现有测试一致（本地 HTTP server 模拟设备端）：

1. **tests/test_api.py**（DeviceConnection 层）：mock server 新增 `/ocr` 端点处理；测试 `ocr` 成功、region 透传、500 错误分支
2. **tests/test_script_api.py**：mock server 新增 `/ocr`；测试 `ocr_on_device` 成功、region 透传、设备不存在、连接错误
3. **tests/test_root_api.py**：测试 `_RootAPI.ocr_on_device` region 参数正确透传到 ScriptAPI（转发层回归重点）
4. **tests/test_mcp.py**：`test_ocr_tool_success` / `test_ocr_tool_device_not_found`（`@patch("autojs_mcp.get_manager")` 模式）

## 验收清单

1. pytest 全绿
2. 前端构建通过
3. 真机验收（经用户确认后执行）：
   - 部署新版 autojs-server.js 到设备
   - `exec_code` 探测脚本确认 gmlkit 可用
   - 桌面工具：全屏识别、圈选识别、结果框叠加显示
   - MCP：`ocr` tool 全屏 + 带 region 调用，验证 texts/bounds 输出
