# 截图功能实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 实现从已连接的 AutoJS 设备截图，自动保存到图片库

**架构：** 新增 `GET /screenshot` 端点直接返回二进制，后端 DeviceConnection 专用方法获取二进制流，ScriptAPI 编排多设备并行截图，RootAPI 组合保存逻辑，前端绑定"执行"按钮

**技术栈：** Python (FastAPI/pywebview), Vue 3 + Element Plus + TypeScript, AutoJS HTTP Server (JavaScript/Rhino)

---

## 文件结构

| # | 文件 | 操作 | 职责 |
|---|------|------|------|
| 1 | `autojs-server.js` | 修改 | 新增 `GET /screenshot` 端点，直接返回 PNG 二进制 |
| 2 | `app/connection.py` | 修改 | DeviceConnection 新增 `screenshot()` 方法 |
| 3 | `app/script_api.py` | 修改 | ScriptAPI 新增 `screenshot()` / `screenshot_multi()` |
| 4 | `main.py` | 修改 | RootAPI 新增 `screenshot_multi()` 编排截图+保存 |
| 5 | `frontend/src/pywebview.d.ts` | 修改 | 添加 `screenshot_multi` 类型声明 |
| 6 | `frontend/src/components/ImageModule.vue` | 修改 | 绑定执行按钮，对接截图流程 |
| 7 | `tests/test_api.py` | 修改 | mock server 添加 `/screenshot` 处理 + DeviceConnection 测试 |
| 8 | `tests/test_script_api.py` | 修改 | ScriptAPI screenshot 测试 |

---

### 任务 1：autojs-server.js — 新增 /screenshot 端点

**文件：**
- 修改：`autojs-server.js:139-164`

- [ ] **步骤 1：在 handleExec 同级添加 handleScreenshot 函数**

```javascript
function handleScreenshot(outputStream) {
    try {
        var img = captureScreen();
        if (!img) {
            sendJson(outputStream, 500, { status: "error", message: "截图失败：captureScreen 返回 null，请检查截图权限" });
            return;
        }
        var bytes = images.toBytes(img, "png");
        img.recycle();
        sendBinaryResponse(outputStream, 200, "OK", "image/png", bytes);
    } catch (e) {
        sendJson(outputStream, 500, { status: "error", message: e.message || String(e) });
    }
}
```

- [ ] **步骤 2：在 route() 函数中注册新路由**

找到 `route()` 函数（约 172-185 行），在 `/exec POST` 的 `else if` 后添加：

```javascript
} else if (path === "/screenshot" && method === "GET") {
    handleScreenshot(outputStream);
```

- [ ] **步骤 3：Commit**

```bash
git add autojs-server.js
git commit -m "feat: autojs-server 新增 /screenshot 端点"
```

---

### 任务 2：connection.py — DeviceConnection.screenshot() + 测试

**文件：**
- 修改：`app/connection.py:140-173`
- 修改：`tests/test_api.py:41-64` (mock server 添加 screenshot 处理)

- [ ] **步骤 1：在 mock server 中添加 /screenshot 处理 + 编写测试**

修改 `tests/test_api.py` 中的 `MockAutoJSHandler`，在 `do_GET` 中添加：

```python
elif self.path == "/screenshot":
    # 返回一个最小 1x1 PNG 的二进制数据
    self.send_response(200)
    self.send_header("Content-Type", "image/png")
    minimal_png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452"
        "00010000000108060000001f15c48900"
        "00000a49444154789c62600000000200"
        "0141f98bc20000000049454e44ae4260"
        "82"
    )
    self.send_header("Content-Length", str(len(minimal_png)))
    self.end_headers()
    self.wfile.write(minimal_png)
else:
```

同时在 `handleExec` 之后（不干扰现有测试），在 `tests/test_api.py` 的 `TestDeviceConnection` 类中添加测试方法：

```python
def test_screenshot_success(self, mock_server):
    host, port, _ = mock_server
    conn = DeviceConnection(host, port, timeout=2.0)
    result = conn.screenshot()
    assert isinstance(result, bytes)
    assert len(result) > 0
    # 验证是有效 PNG
    assert result[:8] == b'\x89PNG\r\n\x1a\n'

def test_screenshot_connection_error(self):
    conn = DeviceConnection("127.0.0.1", 20000, timeout=0.5)
    with pytest.raises(ConnectionError):
        conn.screenshot()
```

- [ ] **步骤 2：运行测试确认失败（screenshot 方法尚未实现）**

运行：`pytest tests/test_api.py::TestDeviceConnection::test_screenshot_success -v`
预期：AttributeError: 'DeviceConnection' object has no attribute 'screenshot'

- [ ] **步骤 3：在 DeviceConnection 类中添加 screenshot() 方法**

在 `connection.py` 中，`exec_script` 方法之后（约 173 行后）添加：

```python
def screenshot(self, timeout: float = 30.0) -> bytes:
    """GET /screenshot 获取设备截图，返回原始 PNG 字节

    Args:
        timeout: 超时秒数（截图可能耗时较长）

    Returns:
        bytes: PNG 图片数据

    Raises:
        ConnectionError
    """
    url = f"{self.base_url}/screenshot"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode("utf-8", errors="replace")).get("message", "")
        except Exception:
            pass
        msg = detail or f"HTTP {e.code}"
        raise ConnectionError(f"screenshot 失败: {msg}") from e
    except Exception as e:
        raise ConnectionError(f"screenshot 失败: {e}") from e
```

- [ ] **步骤 4：运行测试验证通过**

运行：`pytest tests/test_api.py::TestDeviceConnection::test_screenshot_success tests/test_api.py::TestDeviceConnection::test_screenshot_connection_error -v`
预期：两个 PASS

- [ ] **步骤 5：Commit**

```bash
git add app/connection.py tests/test_api.py
git commit -m "feat: DeviceConnection 新增 screenshot() 方法"
```

---

### 任务 3：script_api.py — ScriptAPI.screenshot() + screenshot_multi() + 测试

**文件：**
- 修改：`app/script_api.py:114-163`
- 修改：`tests/test_script_api.py:126-146`

- [ ] **步骤 1：编写测试**

在 `tests/test_script_api.py` 的 `TestCodeExec` 类中添加：

```python
def test_screenshot_device_not_found(self, api):
    with pytest.raises(ValueError, match="设备不在线或不存在"):
        api.screenshot("nonexistent")

def test_screenshot_success(self, api, mock_server):
    host, port, _ = mock_server
    api.add_device_connection("dev_1", host, port)
    result = api.screenshot("dev_1")
    assert result["success"] is True
    assert isinstance(result["data"], bytes)
    assert len(result["data"]) > 0
    assert result["device_id"] == "dev_1"
    assert result["error"] is None

def test_screenshot_multi(self, api, mock_server):
    host, port, _ = mock_server
    api.add_device_connection("dev_1", host, port)
    api.add_device_connection("dev_2", host, port)
    results = api.screenshot_multi(["dev_1", "dev_2"])
    assert len(results) == 2
    for r in results:
        assert r["success"] is True
        assert isinstance(r["data"], bytes)
        assert r["device_id"] in ("dev_1", "dev_2")
```

- [ ] **步骤 2：运行测试确认失败**

运行：`pytest tests/test_script_api.py::TestCodeExec::test_screenshot_success -v`
预期：AttributeError: 'ScriptAPI' object has no attribute 'screenshot'

- [ ] **步骤 3：在 ScriptAPI 类中添加 screenshot() 和 screenshot_multi()**

在 `script_api.py` 中，`code_exec_multi` 方法之后添加：

```python
def screenshot(self, device_id: str, timeout: float = 30.0) -> dict:
    """单设备截图

    Args:
        device_id: 设备 ID
        timeout: 超时秒数

    Returns:
        dict: {"device_id": str, "success": bool, "data": bytes | None, "error": str | None}
    """
    conn = self._connections.get(device_id)
    if not conn:
        raise ValueError(f"设备不在线或不存在: {device_id}")
    try:
        raw_bytes = conn.screenshot(timeout=timeout)
        return {
            "device_id": device_id,
            "success": True,
            "data": raw_bytes,
            "error": None,
        }
    except ConnectionError as e:
        return {
            "device_id": device_id,
            "success": False,
            "data": None,
            "error": str(e),
        }

def screenshot_multi(self, device_ids: list[str], timeout: float = 30.0) -> list[dict]:
    """多设备并行截图

    Args:
        device_ids: 设备 ID 列表
        timeout: 超时秒数

    Returns:
        list[dict]: 每个设备的截图结果
    """
    import concurrent.futures
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(device_ids)) as executor:
        fut_map = {executor.submit(self.screenshot, did, timeout): did for did in device_ids}
        for future in concurrent.futures.as_completed(fut_map):
            try:
                results.append(future.result())
            except Exception as e:
                results.append({
                    "device_id": fut_map[future],
                    "success": False,
                    "data": None,
                    "error": str(e),
                })
    return results
```

- [ ] **步骤 4：运行测试验证通过**

运行：`pytest tests/test_script_api.py::TestCodeExec -v`
预期：所有测试 PASS（包括原有 code_exec 测试和新 screenshot 测试）

- [ ] **步骤 5：Commit**

```bash
git add app/script_api.py tests/test_script_api.py
git commit -m "feat: ScriptAPI 新增 screenshot / screenshot_multi"
```

---

### 任务 4：main.py — RootAPI 新增 screenshot_multi

**文件：**
- 修改：`main.py:95-118`

- [ ] **步骤 1：导入 datetime 和 base64（如果尚未导入）**

在 `main.py` 顶部添加：

```python
import base64
from datetime import datetime
```

- [ ] **步骤 2：在 RootAPI 类中添加 screenshot_multi 方法**

在 `code_exec_multi` 转发之后（约 116 行后）添加：

```python
def screenshot_multi(self, device_ids: list[str]) -> list[dict]:
    """多设备截图并保存到图片库"""
    results = self._script.screenshot_multi(device_ids)
    for r in results:
        if r["success"] and r["data"]:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            device_tag = r["device_id"][:8]
            filename = f"screenshot_{device_tag}_{ts}.png"
            b64_data = base64.b64encode(r["data"]).decode("ascii")
            save_result = self._image.save_image(filename, b64_data)
            r["filename"] = save_result.get("id", filename)
        else:
            r["filename"] = None
        r.pop("data", None)  # pywebview 无法序列化 bytes
    return results
```

- [ ] **步骤 3：Commit**

```bash
git add main.py
git commit -m "feat: RootAPI 新增 screenshot_multi 编排截图+保存"
```

---

### 任务 5：pywebview.d.ts — 类型声明

**文件：**
- 修改：`frontend/src/pywebview.d.ts:43-52`

- [ ] **步骤 1：添加 screenshot_multi 类型签名**

在 `pywebview.d.ts` 的 `api` 接口中，`code_exec_multi` 之后添加：

```typescript
// 截图
screenshot_multi: (device_ids: string[]) => Promise<{
  device_id: string; success: boolean; filename?: string | null; error?: string | null
}[]>
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/pywebview.d.ts
git commit -m "feat: 添加 screenshot_multi 类型声明"
```

---

### 任务 6：ImageModule.vue — 绑定执行按钮

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：导入 useDevices composable**

在 `<script setup>` 区域顶部添加导入（约 258 行附近）：

```typescript
import { useDevices } from '@/composables/useDevices'
const { selectedIds } = useDevices()
```

- [ ] **步骤 2：添加 executeScreenshot 方法**

在 `onPaste` 函数之前（约 838 行附近）添加：

```typescript
// ---- 截图功能 ----

async function executeScreenshot() {
  const ids = [...selectedIds.value]
  if (ids.length === 0) {
    ElMessage.warning('请先在设备面板中勾选要截图的设备')
    return
  }

  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('截图功能需要 pywebview 环境')
    return
  }

  try {
    const results = await api.screenshot_multi(ids) as {
      device_id: string; success: boolean; filename?: string | null; error?: string | null
    }[]

    let successCount = 0
    for (const r of results) {
      if (r.success) {
        successCount++
      } else {
        ElMessage.error(`设备 ${r.device_id.slice(0, 8)} 截图失败: ${r.error || '未知错误'}`)
      }
    }

    if (successCount > 0) {
      ElMessage.success(`截图成功 ${successCount}/${results.length}`)
      await refreshImageList()
      if (images.length > 0) {
        selectedId.value = images[0].id
      }
    }
  } catch (e) {
    ElMessage.error('截图失败: ' + String(e))
  }
}
```

- [ ] **步骤 3：绑定"执行"按钮的点击事件**

找到截图功能的"执行"按钮（约 249 行）：

```html
<el-button type="primary" size="small" class="exec-btn">▶ 执行</el-button>
```

修改为：

```html
<el-button type="primary" size="small" class="exec-btn" @click="executeScreenshot">▶ 执行</el-button>
```

- [ ] **步骤 4：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: ImageModule 截图功能绑定执行按钮"
```

---
