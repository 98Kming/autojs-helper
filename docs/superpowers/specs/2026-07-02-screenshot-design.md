# 截图功能设计规格

## 概述

为 autojs-helper 实现设备截图功能：从已连接的 AutoJS 设备截取屏幕，自动保存到图片库。

## 数据流

```
用户在 DevicePanel 勾选设备 → 进入图像 tab → 点击"截图" → 点击"执行"
    │
    ▼
前端调 api.screenshot_multi(device_ids)
    │
    ▼
RootAPI.screenshot_multi():
  for each device:
    ScriptAPI.screenshot() → DeviceConnection.screenshot()
      → GET /screenshot (binary) → bytes
    → base64 编码 → ImageAPI.save_image() → 存到 ~/.autojs-helper/images/
    → 返回 {device_id, success, filename, error}
    │
    ▼
前端刷新图片列表，显示成功/失败消息
```

## 修改清单

### 1. autojs-server.js — 新增 /screenshot 端点

位置：`handleExec` 同级，注册到 `route()` 函数

```
GET /screenshot → captureScreen() → images.toBytes("png") → image/png 二进制响应
```

- 成功：`sendBinaryResponse(200, "OK", "image/png", bytes)`
- 失败：`sendJson(500, {status:"error", message:"..."})`
- 无 eval、无 JSON 解析、无类型检测，比走 /exec 更高效

### 2. connection.py — DeviceConnection 新增 screenshot()

```python
def screenshot(self, timeout: float = 30.0) -> bytes:
    """GET /screenshot, 返回原始图片字节"""
```

- 独立方法，不沾 exec_script 的 JSON 逻辑
- 直接返回 `resp.read()` 原始字节
- HTTP 错误时提取响应体中的 message

### 3. script_api.py — ScriptAPI 新增 screenshot / screenshot_multi

```python
def screenshot(self, device_id: str, timeout: float = 30.0) -> dict:
    """单设备截图，返回 bytes data"""

def screenshot_multi(self, device_ids: list[str], timeout: float = 30.0) -> list[dict]:
    """多设备并行截图"""
```

- 风格与 `code_exec_multi` 一致
- 并行使用 ThreadPoolExecutor

### 4. main.py — RootAPI 新增 screenshot_multi

```python
def screenshot_multi(self, device_ids: list[str]) -> list[dict]:
```

- 编排：调 ScriptAPI 截图 → base64 编码 → ImageAPI.save_image → 返回结果
- 文件名：`screenshot_{device_id[:8]}_{timestamp}.png`
- 移除 `data` 字段（pywebview 不支持序列化 bytes）

### 5. pywebview.d.ts — 类型声明

添加 `screenshot_multi` 的类型签名。

### 6. ImageModule.vue — 绑定执行按钮

修改：

导入 `useDevices` composable（模块级单例，与 DevicePanel 共享状态）：
```typescript
import { useDevices } from '@/composables/useDevices'
const { selectedIds } = useDevices()
```

替换截图功能"执行"按钮的占位状态：
- "执行"按钮绑定 `executeScreenshot()` 方法
- 方法内：检查 `selectedIds` 是否为空 → 提示"请先选择设备"
- 调用 `api.screenshot_multi(device_ids)`
- 按设备遍历结果：success 的 ElMessage.success，失败的 ElMessage.error
- 成功后 `await refreshImageList()` 刷新图片列表
- 刷新后自动选中新截图的图片

## 边界情况

- 无勾选设备：前端提示"请先选择设备"
- 设备连接断开：screenshot() 返回 `{success: false, error: "..."}`，前端显示失败设备
- 截图权限未授予：captureScreen() 返回 null，服务器返回错误
- 多设备部分成功：success 为 true 的走保存，失败的在消息中列出
- 同名文件：ImageAPI._unique_path 自动处理
