# 传输文件/照片覆盖选项 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。
>
> **提交规则：** 按全局 CLAUDE.md 规则不自动 commit；每个 commit 步骤先展示 `git status` + `git diff --stat` 摘要，经确认后再提交，commit message 使用简洁中文。

**目标：** 文件传输与照片发送的目录弹窗内新增"覆盖同名文件"checkbox，勾选则设备端直接覆盖同名文件，选择按传输类型分开记忆（settings 表），默认不覆盖。

**架构：** 覆盖判定收敛在设备端 autojs-server.js `handleUpload`（新增 `overwrite` query 参数，覆盖模式走"临时文件 + rename 原子替换"）；PC 侧 `connection.py → script_api.py/file_api.py → _RootAPI` 逐层透传 `overwrite: bool = False`；前端两个弹窗由 `ElMessageBox.prompt` 改为 `ElMessageBox.confirm` + 自定义 VNode（目录 input + checkbox），复用 `get_remembered_path`/`set_remembered_path` 读写 settings。

**技术栈：** Python 3（pywebview）、Rhino/Java 设备端脚本（autojs-server.js）、Vue 3 + Element Plus + Vitest。

**规格：** [docs/superpowers/specs/2026-08-20-transfer-overwrite-design.md](../specs/2026-08-20-transfer-overwrite-design.md)

---

## 文件结构

| 文件 | 职责 | 变更 |
|---|---|---|
| `autojs-server.js` | 设备端 HTTP 服务，上传端点 | 修改：handleUpload 支持 overwrite |
| `app/connection.py` | 设备连接层，HTTP 上传 | 修改：upload_file 加 overwrite |
| `app/script_api.py` | 脚本/图片发送 API | 修改：send_image_to_device 加 overwrite |
| `app/file_api.py` | PC 文件传输 API | 修改：upload_files 加 overwrite |
| `main.py` | `_RootAPI` 转发层 | 修改：两个入口加 overwrite |
| `frontend/src/pywebview.d.ts` | pywebview API 类型 | 修改：两个签名加 overwrite? |
| `frontend/src/components/DeviceDetail.vue` | 文件传输弹窗 | 修改：VNode 弹窗 + checkbox + 记忆 |
| `frontend/src/components/ImageModule.vue` | 照片发送弹窗 | 修改：同上 |
| `tests/test_root_api.py` | 转发层测试 | 修改：overwrite 透传 |
| `tests/test_script_api.py` | ScriptAPI + 真实 HTTP 测试 | 修改：URL overwrite 参数 |
| `tests/test_file_api.py` | FileTransferAPI 测试 | 修改：overwrite 透传 |
| `frontend/src/components/DeviceDetail.test.ts` | 文件传输前端测试 | 修改：confirm mock + 新增用例 |
| `frontend/src/components/ImageModule.test.ts` | 照片发送前端测试 | 修改：confirm mock + 新增用例 |

## 任务 1：设备端 autojs-server.js 支持 overwrite

**文件：**
- 修改：`autojs-server.js:441-501`（handleUpload）

- [ ] **步骤 1：handleUpload 解析 overwrite 参数**

在 `autojs-server.js` 的 `if (!name || name.indexOf("/") >= 0 || name.indexOf("..") >= 0)` 校验块之后（L448-451）、`dir = dir.replace(/\/+$/, "")` 之前插入：

```js
        // 覆盖模式：值为 1/true 视为真，直接覆盖同名文件
        var overwrite = params.overwrite === "1" || params.overwrite === "true";
```

- [ ] **步骤 2：插入覆盖分支（tmp + rename 原子替换）**

在 `dir = dir.replace(/\/+$/, "")` 与 `var dirFile = new java.io.File(dir);` 之间插入（即 L452-454 之间）：

```js
        // 覆盖模式：写临时文件成功后 rename 替换；直接 FileOutputStream 打开同名文件会立即截断，
        // 中途失败（socket 超时等）原文件已损坏，tmp + rename 保证失败时原文件完好
        if (overwrite) {
            var tmp = new java.io.File(dirFile, name + ".tmp");
            var fos = new java.io.FileOutputStream(tmp);
            var written = 0;
            var buffer = java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE, 65536);
            try {
                while (written < contentLength) {
                    var n = inputStream.read(buffer, 0, 65536);
                    if (n < 0) break;
                    fos.write(buffer, 0, n);
                    written += n;
                }
            } finally {
                fos.close();
            }
            if (written !== contentLength) {
                tmp.delete();
                sendJson(outputStream, 500, { success: false, error: "上传不完整: " + written + "/" + contentLength });
                return;
            }
            if (!tmp.renameTo(new java.io.File(dirFile, name))) {
                tmp.delete();
                sendJson(outputStream, 500, { success: false, error: "覆盖目标文件失败: " + name });
                return;
            }
            sendJson(outputStream, 200, { success: true, path: dir + "/" + name });
            return;
        }
```

注意：插入位置在 `dirFile` 声明之前（`tmp`/`fos` 使用 `dirFile`，且现有自动改名逻辑中 `target` 保持原声明位置不变，非覆盖模式行为完全不变）。

- [ ] **步骤 3：catch 块清理 tmp 残留**

现有 catch 块（L497-501）只删 `target`，覆盖模式中途异常会残留 `.tmp` 文件。替换为：

```js
    } catch (e) {
        // 上传中途异常（如 socket 超时）时清理已创建的目标文件/临时文件，避免残留
        try { if (target) target.delete(); } catch (e2) {}
        try { if (tmp) tmp.delete(); } catch (e3) {}
        sendJson(outputStream, 500, { success: false, error: e.message || String(e) });
    }
```

`tmp` 由 `var` 声明提升到函数作用域，非覆盖模式下为 `undefined`，`if (tmp)` 安全。

- [ ] **步骤 4：语法检查**

运行：`node --check autojs-server.js`
预期：无输出、退出码 0

- [ ] **步骤 5：提交**

```bash
git add autojs-server.js
git commit -m "feat: 设备端上传支持 overwrite 覆盖同名文件（tmp+rename 原子替换）"
```

## 任务 2：照片链 overwrite 透传（connection → script_api → _RootAPI）

**文件：**
- 修改：`app/connection.py:292-325`
- 修改：`app/script_api.py:297-351`
- 修改：`main.py:155-158`
- 测试：`tests/test_root_api.py`（TestRootAPISendImage 类）、`tests/test_script_api.py`

- [ ] **步骤 1：编写失败的透传测试**

在 `tests/test_root_api.py` 的 `TestRootAPISendImage` 类末尾追加 2 个测试：

```python
    def test_send_image_overwrite_forwarded(self, root_api):
        """overwrite=True 透传到 ScriptAPI.send_image_to_device"""
        root_api._script.send_image_to_device = mock.Mock(return_value={
            "device_id": "dev1", "success": True,
            "path": "/sdcard/AutoJS6/images/a.png", "error": None,
        })
        result = root_api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images", overwrite=True)
        assert result["success"] is True
        root_api._script.send_image_to_device.assert_called_once_with(
            "dev1", "a.png", "/sdcard/AutoJS6/images", image_api=mock.ANY, overwrite=True)

    def test_send_image_overwrite_default_false(self, root_api):
        """缺省时透传 overwrite=False"""
        root_api._script.send_image_to_device = mock.Mock(return_value={
            "device_id": "dev1", "success": False,
            "path": None, "error": "x",
        })
        root_api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images")
        root_api._script.send_image_to_device.assert_called_once_with(
            "dev1", "a.png", "/sdcard/AutoJS6/images", image_api=mock.ANY, overwrite=False)
```

同时更新现有 `test_send_image_to_device_forwards`（L362-363）的断言，加 `overwrite=False`：

```python
        root_api._script.send_image_to_device.assert_called_once_with(
            "dev1", "a.png", "/sdcard/AutoJS6/images", image_api=mock.ANY, overwrite=False)
```

在 `tests/test_script_api.py` 的 `test_send_image_to_device_name_encoded` 之后追加 2 个测试（复用该测试中 `minimal_png` + `image_api.save_image` 的模式，`mock_server[2].RequestHandlerClass.upload_log` 记录请求 path 与 body）：

```python
    def test_send_image_to_device_overwrite_url_param(self, api, mock_server, image_api):
        """overwrite=True 时请求 URL 含 overwrite=1"""
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("template.png", b64)
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "template.png", "/sdcard/AutoJS6/images",
                                          image_api=image_api, overwrite=True)
        assert result["success"] is True
        path, _ = mock_server[2].RequestHandlerClass.upload_log[-1]
        assert "overwrite=1" in path

    def test_send_image_to_device_default_no_overwrite_param(self, api, mock_server, image_api):
        """默认（不覆盖）请求 URL 不含 overwrite 参数"""
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("template.png", b64)
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "template.png", "/sdcard/AutoJS6/images",
                                          image_api=image_api)
        assert result["success"] is True
        path, _ = mock_server[2].RequestHandlerClass.upload_log[-1]
        assert "overwrite" not in path
```

- [ ] **步骤 2：运行测试确认失败**

运行：`python -m pytest tests/test_root_api.py::TestRootAPISendImage tests/test_script_api.py -k "overwrite or send_image_to_device_forwards" -v`
预期：新增测试 FAIL（`TypeError: ... got an unexpected keyword argument 'overwrite'`）

- [ ] **步骤 3：实现三层透传**

**connection.py** 签名与 URL（L292-309）：

```python
    def upload_file(self, target_dir: str, filename: str, data: bytes,
                    timeout: float = 60.0, overwrite: bool = False) -> dict:
        """POST /upload 上传图片到设备存储

        Args:
            target_dir: 设备端目标目录（绝对路径）
            filename: 目标文件名
            data: 图片原始字节
            timeout: 超时秒数（大图传输预留）
            overwrite: True 时覆盖同名文件，False 时设备端自动改名

        Returns:
            dict: {"success": True, "path": "..."}
                  或 {"success": False, "error": "..."}

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/upload?dir={quote(target_dir, safe='')}&name={quote(filename, safe='')}"
        if overwrite:
            url += "&overwrite=1"
```

**script_api.py** 签名（L297-299）与调用（L340）：

```python
    def send_image_to_device(self, device_id: str, img_id: str, target_dir: str,
                             image_api: ImageAPI | None = None,
                             timeout: float = 60.0,
                             overwrite: bool = False) -> dict:
```

```python
            resp = conn.upload_file(target_dir, img_id, raw, timeout=timeout, overwrite=overwrite)
```

docstring 的 `timeout: 超时秒数（大图传输预留）` 行后追加 `overwrite: True 时覆盖同名文件，False 时设备端自动改名`。

**main.py**（L155-158）：

```python
    def send_image_to_device(self, device_id: str, img_id: str, target_dir: str,
                             overwrite: bool = False) -> dict:
        # 只透传 device_id/img_id/target_dir/overwrite，timeout 用 ScriptAPI 默认值
        return self._script.send_image_to_device(device_id, img_id, target_dir,
                                                 image_api=self._image, overwrite=overwrite)
```

- [ ] **步骤 4：运行测试确认通过**

运行：`python -m pytest tests/test_root_api.py::TestRootAPISendImage tests/test_script_api.py -k "overwrite or send_image_to_device" -v`
预期：全部 PASS

- [ ] **步骤 5：提交**

```bash
git add app/connection.py app/script_api.py main.py tests/test_root_api.py tests/test_script_api.py
git commit -m "feat: 照片发送支持 overwrite 参数，逐层透传到设备端"
```

## 任务 3：文件链 overwrite 透传（file_api → _RootAPI）

**文件：**
- 修改：`app/file_api.py:60-106`
- 修改：`main.py:160-162`
- 测试：`tests/test_root_api.py`（TestRootAPIUploadFiles 类）、`tests/test_file_api.py`

- [ ] **步骤 1：编写失败的透传测试**

在 `tests/test_root_api.py` 的 `TestRootAPIUploadFiles` 类末尾追加 2 个测试：

```python
    def test_upload_files_overwrite_forwarded(self, root_api):
        """overwrite=True 透传到 FileTransferAPI"""
        root_api._file.upload_files = mock.Mock(return_value={
            "success": True, "cancelled": False, "reason": None,
            "results": [{"name": "a.js", "size": 10, "path": "/sdcard/a.js", "error": None}],
        })
        result = root_api.upload_files("dev1", "/sdcard/Download", overwrite=True)
        assert result["success"] is True
        root_api._file.upload_files.assert_called_once_with("dev1", "/sdcard/Download", overwrite=True)

    def test_upload_files_overwrite_default_false(self, root_api):
        """缺省时透传 overwrite=False"""
        root_api._file.upload_files = mock.Mock(return_value={
            "success": False, "cancelled": False, "reason": "x", "results": [],
        })
        root_api.upload_files("dev1", "/sdcard/Download")
        root_api._file.upload_files.assert_called_once_with("dev1", "/sdcard/Download", overwrite=False)
```

同时更新现有 `test_upload_files_forwards`（L387）的断言：

```python
        root_api._file.upload_files.assert_called_once_with("dev1", "/sdcard/Download", overwrite=False)
```

在 `tests/test_file_api.py` 末尾追加新类：

```python
class TestUploadFilesOverwrite:
    """upload_files overwrite 参数透传到 conn.upload_file"""

    def test_overwrite_forwarded_to_conn(self, api_pair, tmp_path):
        """overwrite=True 时 conn.upload_file 收到 overwrite=True"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/sdcard/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard", overwrite=True)
        conn.upload_file.assert_called_once_with("/sdcard", "a.js", b"x", overwrite=True)

    def test_overwrite_default_false(self, api_pair, tmp_path):
        """缺省时 conn.upload_file 收到 overwrite=False"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/sdcard/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard")
        conn.upload_file.assert_called_once_with("/sdcard", "a.js", b"x", overwrite=False)
```

- [ ] **步骤 2：运行测试确认失败**

运行：`python -m pytest tests/test_root_api.py::TestRootAPIUploadFiles tests/test_file_api.py -k "overwrite or upload_files_forwards" -v`
预期：新增测试 FAIL（TypeError）

- [ ] **步骤 3：实现两层透传**

**file_api.py** 签名（L60）与调用（L91）：

```python
    def upload_files(self, device_id: str, target_dir: str, overwrite: bool = False) -> dict:
        """选择本地文件并逐个上传到设备

        Args:
            device_id: 设备 ID
            target_dir: 设备端目标目录（绝对路径）
            overwrite: True 时覆盖同名文件，False 时设备端自动改名

        Returns:
            dict: {"success", "cancelled", "reason",
                   "results": [{"name", "size", "path", "error"}]}
        """
```

```python
                resp = conn.upload_file(target_dir, entry["name"], data, overwrite=overwrite)
```

**main.py**（L160-162）：

```python
    def upload_files(self, device_id: str, target_dir: str, overwrite: bool = False) -> dict:
        # 只透传 device_id/target_dir/overwrite，文件选择在 FileTransferAPI 内完成
        return self._file.upload_files(device_id, target_dir, overwrite=overwrite)
```

- [ ] **步骤 4：运行测试确认通过**

运行：`python -m pytest tests/test_root_api.py::TestRootAPIUploadFiles tests/test_file_api.py -v`
预期：全部 PASS

- [ ] **步骤 5：提交**

```bash
git add app/file_api.py main.py tests/test_root_api.py tests/test_file_api.py
git commit -m "feat: 文件传输支持 overwrite 参数，逐层透传到设备端"
```

## 任务 4：pywebview.d.ts 类型更新

**文件：**
- 修改：`frontend/src/pywebview.d.ts:86-94`

- [ ] **步骤 1：更新两个签名**

```ts
        // 发送到设备
        send_image_to_device: (device_id: string, img_id: string, target_dir: string, overwrite?: boolean) => Promise<{
          device_id: string; success: boolean; path?: string | null; error?: string | null
        }>

        // 文件传输（PC→设备）
        upload_files: (device_id: string, target_dir: string, overwrite?: boolean) => Promise<{
          success: boolean; cancelled: boolean; reason?: string | null;
          results?: { name: string; size: number; path: string | null; error: string | null }[]
        }>
```

- [ ] **步骤 2：类型检查**

运行：`cd frontend && npx vue-tsc --noEmit`
预期：退出码 0（此时组件尚未改，类型仍兼容——overwrite 为可选参数）

- [ ] **步骤 3：提交**

```bash
git add frontend/src/pywebview.d.ts
git commit -m "types: 传输 API 增加 overwrite 可选参数"
```

## 任务 5：DeviceDetail.vue 弹窗改造 + 测试

**文件：**
- 修改：`frontend/src/components/DeviceDetail.vue:30-89`（script 部分）
- 修改：`frontend/src/components/DeviceDetail.test.ts`（全量重写）

- [ ] **步骤 1：改造组件弹窗**

替换 `DeviceDetail.vue` 中 script 段（L30-89 之间的 `handleUploadFiles` 及常量/状态）。顶部 import 增加 `h`：

```ts
import { h, ref } from 'vue'
```

常量与弹窗状态（替换 L31-33）：

```ts
const UPLOAD_TARGET_DIR_KEY = 'upload-target-dir'
const UPLOAD_OVERWRITE_KEY = 'file-upload-overwrite'

const uploading = ref(false)
// 弹窗内受控状态（VNode 绑定，Element Plus MessageBox 的自定义 message 无法用 v-model）
const dirInput = ref('')
const overwriteInput = ref(false)
```

`handleUploadFiles`（整体替换 L35-89）：

```ts
async function handleUploadFiles() {
  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('传输功能需要 pywebview 环境')
    return
  }
  try {
    const [dir, overwrite] = await Promise.all([
      api.get_remembered_path(UPLOAD_TARGET_DIR_KEY),
      api.get_remembered_path(UPLOAD_OVERWRITE_KEY),
    ])
    dirInput.value = dir?.value || '/sdcard/Download'
    overwriteInput.value = overwrite?.value === '1'
  } catch { /* 读取失败用默认目录与默认不覆盖 */ }
  try {
    await ElMessageBox.confirm(
      h('div', { class: 'transfer-dialog' }, [
        h('input', {
          value: dirInput.value,
          onInput: (e: Event) => { dirInput.value = (e.target as HTMLInputElement).value },
        }),
        h('label', { style: 'display:flex;align-items:center;margin-top:8px;' }, [
          h('input', {
            type: 'checkbox',
            checked: overwriteInput.value,
            onChange: (e: Event) => { overwriteInput.value = (e.target as HTMLInputElement).checked },
          }),
          h('span', { style: 'margin-left:6px;' }, '覆盖同名文件'),
        ]),
      ]),
      '传输文件到设备',
      { confirmButtonText: '选择文件…', cancelButtonText: '取消' },
    )
  } catch {
    return // 用户取消，不写回记忆
  }
  const targetDir = dirInput.value
  if (!targetDir.startsWith('/')) {
    ElMessage.warning('目录必须是绝对路径（以 / 开头）')
    return
  }
  try {
    await api.set_remembered_path(UPLOAD_TARGET_DIR_KEY, targetDir)
  } catch { /* 记忆失败不阻塞上传 */ }
  try {
    await api.set_remembered_path(UPLOAD_OVERWRITE_KEY, overwriteInput.value ? '1' : '0')
  } catch { /* 记忆失败不阻塞上传 */ }
  uploading.value = true
  try {
    const res = await api.upload_files(props.device.id, targetDir, overwriteInput.value)
    if (res.cancelled) return
    if (res.reason) {
      ElMessage.error(res.reason)
      return
    }
    const results = res.results || []
    const ok = results.filter(r => !r.error)
    const fail = results.filter(r => r.error)
    if (fail.length === 0) {
      ElMessage.success(`已传输 ${ok.length} 个文件到设备`)
    } else {
      ElMessage.warning(`成功 ${ok.length} 个，失败 ${fail.length} 个`)
      for (const r of fail) ElMessage.error(`${r.name}: ${r.error}`)
    }
  } catch (e) {
    ElMessage.error('传输失败: ' + String(e))
  } finally {
    uploading.value = false
  }
}
```

- [ ] **步骤 2：重写组件测试**

用以下完整内容替换 `frontend/src/components/DeviceDetail.test.ts`：

```ts
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ElMessage, ElMessageBox } from 'element-plus'
import DeviceDetail from './DeviceDetail.vue'
import type { DeviceInfo } from '@/types/device'

// 用 Partial<DeviceInfo> 而非 Record<string, unknown>：
// 后者会把 status 拓宽成 string，无法赋给 DeviceInfo.status（DeviceStatus）
function makeDevice(overrides: Partial<DeviceInfo> = {}): DeviceInfo {
  return {
    id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
    latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
    reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: false,
    ...overrides,
  }
}

// 按 key 返回记忆值：get_remembered_path 是通用 key-value 存储
function memoryMock(entries: Record<string, string | null>) {
  return vi.fn().mockImplementation((key: string) =>
    Promise.resolve({ key, value: entries[key] ?? null }))
}

describe('DeviceDetail - 传输文件', () => {
  beforeEach(() => {
    ;(window as any).pywebview = {
      api: {
        upload_files: vi.fn().mockResolvedValue({
          success: true, cancelled: false, reason: null,
          results: [{ name: 'a.js', size: 10, path: '/sdcard/Download/a.js', error: null }],
        }),
        get_remembered_path: memoryMock({}),
        set_remembered_path: vi.fn().mockResolvedValue({ success: true }),
      },
    }
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  function findUploadBtn(wrapper: ReturnType<typeof mount>) {
    return wrapper.findAll('button').find(b => b.text().includes('传输文件'))
  }

  function clickUpload(wrapper: ReturnType<typeof mount>) {
    return findUploadBtn(wrapper)!.trigger('click')
  }

  it('在线设备显示「传输文件」按钮', () => {
    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    expect(findUploadBtn(wrapper)).toBeDefined()
  })

  it('离线设备不显示「传输文件」按钮', () => {
    const wrapper = mount(DeviceDetail, { props: { device: makeDevice({ status: 'offline' }) } })
    expect(findUploadBtn(wrapper)).toBeUndefined()
  })

  it('确认弹窗后调用 upload_files，透传目录与默认不覆盖', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/Download', false)
  })

  it('全部成功时 ElMessage.success 提示数量', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    const successSpy = vi.spyOn(ElMessage, 'success')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(successSpy).toHaveBeenCalledWith(expect.stringContaining('已传输 1 个文件'))
  })

  it('部分失败时 ElMessage.warning 提示成功/失败数量并逐条报错', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: false, reason: null,
      results: [
        { name: 'a.js', size: 10, path: '/sdcard/Download/a.js', error: null },
        { name: 'b.js', size: 20, path: null, error: '创建目录失败' },
      ],
    })
    const warningSpy = vi.spyOn(ElMessage, 'warning')
    const errorSpy = vi.spyOn(ElMessage, 'error')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(warningSpy).toHaveBeenCalledWith(expect.stringContaining('成功 1 个，失败 1 个'))
    expect(errorSpy).toHaveBeenCalledWith('b.js: 创建目录失败')
  })

  it('取消文件选择（cancelled）时静默返回', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: true, reason: null, results: [],
    })
    const successSpy = vi.spyOn(ElMessage, 'success')
    const warningSpy = vi.spyOn(ElMessage, 'warning')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(successSpy).not.toHaveBeenCalled()
    expect(warningSpy).not.toHaveBeenCalled()
  })

  it('用户取消弹窗时静默返回且不写回记忆', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockRejectedValue('cancel')
    const uploadMock = (window as any).pywebview.api.upload_files
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).not.toHaveBeenCalled()
    expect(setMock).not.toHaveBeenCalled()
  })

  it('目录不以 / 开头时提示警告且不调用 upload_files', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': 'sdcard' })
    const uploadMock = (window as any).pywebview.api.upload_files
    const warningSpy = vi.spyOn(ElMessage, 'warning')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(warningSpy).toHaveBeenCalledWith(expect.stringContaining('绝对路径'))
    expect(uploadMock).not.toHaveBeenCalled()
  })

  it('upload_files 抛异常时 ElMessage.error 提示传输失败', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockRejectedValue(new Error('设备不在线或不存在'))
    const errorSpy = vi.spyOn(ElMessage, 'error')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(errorSpy).toHaveBeenCalledWith(expect.stringContaining('传输失败'))
  })

  it('返回 reason 时 ElMessage.error 提示原因且不统计结果', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: false, reason: '目标目录不能为空', results: [],
    })
    const errorSpy = vi.spyOn(ElMessage, 'error')
    const successSpy = vi.spyOn(ElMessage, 'success')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(errorSpy).toHaveBeenCalledWith('目标目录不能为空')
    expect(successSpy).not.toHaveBeenCalled()
  })

  it('记忆目录作为默认值透传', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': '/sdcard/AutoJS6' })
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/AutoJS6', false)
  })

  it('确认后写回目录记忆与覆盖选择', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': '/sdcard/test' })
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(setMock).toHaveBeenCalledWith('upload-target-dir', '/sdcard/test')
    expect(setMock).toHaveBeenCalledWith('file-upload-overwrite', '0')
  })

  it('非法目录不调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': 'sdcard' })
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(setMock).not.toHaveBeenCalled()
  })

  it('记忆覆盖=1 时透传 overwrite=true 并写回 1', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({
      'upload-target-dir': '/sdcard/test',
      'file-upload-overwrite': '1',
    })
    const uploadMock = (window as any).pywebview.api.upload_files
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/test', true)
    expect(setMock).toHaveBeenCalledWith('file-upload-overwrite', '1')
  })

  it('get_remembered_path 失败时用默认目录与默认不覆盖', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = vi.fn().mockRejectedValue(new Error('db error'))
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/Download', false)
  })

  it('set_remembered_path 失败不阻塞上传', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': '/sdcard/test' })
    ;(window as any).pywebview.api.set_remembered_path = vi.fn().mockRejectedValue(new Error('db error'))
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/test', false)
  })
})
```

- [ ] **步骤 3：运行前端测试**

运行：`cd frontend && npx vitest run src/components/DeviceDetail.test.ts`
预期：全部 PASS

- [ ] **步骤 4：提交**

```bash
git add frontend/src/components/DeviceDetail.vue frontend/src/components/DeviceDetail.test.ts
git commit -m "feat: 文件传输弹窗支持覆盖同名文件选项并记忆"
```

## 任务 6：ImageModule.vue 弹窗改造 + 测试

**文件：**
- 修改：`frontend/src/components/ImageModule.vue:1230-1293`
- 修改：`frontend/src/components/ImageModule.test.ts:648-839`（"发送到设备" describe 块）

- [ ] **步骤 1：改造组件弹窗**

确认 ImageModule.vue 顶部已 `import { h, ref } from 'vue'`（若未 import h，先补上）。替换 L1231-1293：

```ts
// ---- 发送到设备 ----
const SEND_TARGET_DIR_KEY = 'send-image-target-dir'
const SEND_OVERWRITE_KEY = 'image-send-overwrite'
// 弹窗内受控状态（VNode 绑定，无法用 v-model）
const sendDirInput = ref('')
const sendOverwriteInput = ref(false)

async function sendImagesToDevices(ids: string[]) {
  if (ids.length === 0) return
  const deviceIds = [...deviceSelectedIds.value]
  if (deviceIds.length === 0) {
    ElMessage.warning('请先在设备面板中勾选设备')
    return
  }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('发送功能需要 pywebview 环境'); return }

  try {
    const [dir, overwrite] = await Promise.all([
      api.get_remembered_path(SEND_TARGET_DIR_KEY),
      api.get_remembered_path(SEND_OVERWRITE_KEY),
    ])
    sendDirInput.value = dir?.value || '/sdcard/AutoJS6/images'
    sendOverwriteInput.value = overwrite?.value === '1'
  } catch { /* 读取失败用默认目录与默认不覆盖 */ }
  try {
    await ElMessageBox.confirm(
      h('div', { class: 'send-dialog' }, [
        h('input', {
          value: sendDirInput.value,
          onInput: (e: Event) => { sendDirInput.value = (e.target as HTMLInputElement).value },
        }),
        h('label', { style: 'display:flex;align-items:center;margin-top:8px;' }, [
          h('input', {
            type: 'checkbox',
            checked: sendOverwriteInput.value,
            onChange: (e: Event) => { sendOverwriteInput.value = (e.target as HTMLInputElement).checked },
          }),
          h('span', { style: 'margin-left:6px;' }, '覆盖同名文件'),
        ]),
      ]),
      '发送到设备',
      { confirmButtonText: '发送', cancelButtonText: '取消' },
    )
  } catch {
    return // 用户取消，不写回记忆
  }
  const targetDir = sendDirInput.value
  if (!targetDir.startsWith('/')) {
    ElMessage.warning('目录必须是绝对路径（以 / 开头）')
    return
  }
  // 记住本次目录与覆盖选择，下次发送时作为弹窗默认值
  try {
    await api.set_remembered_path(SEND_TARGET_DIR_KEY, targetDir)
  } catch { /* 记忆失败不阻塞发送 */ }
  try {
    await api.set_remembered_path(SEND_OVERWRITE_KEY, sendOverwriteInput.value ? '1' : '0')
  } catch { /* 记忆失败不阻塞发送 */ }

  const total = ids.length * deviceIds.length
  let successCount = 0
  try {
    for (const imgId of ids) {
      const results = await Promise.all(deviceIds.map(device_id =>
        api.send_image_to_device(device_id, imgId, targetDir, sendOverwriteInput.value)
      ))
      for (const r of results) {
        if (r.success) {
          successCount++
        } else {
          ElMessage.error(`设备 ${r.device_id.slice(0, 8)} 发送 ${imgId} 失败: ${r.error || '未知错误'}`)
        }
      }
    }
  } catch (e) {
    ElMessage.error('发送失败: ' + String(e))
    return
  }
  if (successCount > 0) {
    ElMessage.success(`已发送 ${successCount}/${total} 份到设备`)
  }
}
```

- [ ] **步骤 2：改造"发送到设备"测试块**

将 `ImageModule.test.ts` 的 `describe('ImageModule - 发送到设备', ...)` 块（L648-839）整体替换为：

```ts
describe('ImageModule - 发送到设备', () => {
  afterEach(() => {
    // 还原 ElMessageBox.confirm 的 spy，避免影响其他用例
    vi.restoreAllMocks()
  })

  // 按 key 返回记忆值：get_remembered_path 是通用 key-value 存储
  function memoryMock(entries: Record<string, string | null>) {
    return vi.fn().mockImplementation((key: string) =>
      Promise.resolve({ key, value: entries[key] ?? null }))
  }

  // 勾选一台设备 + 选中一张图 + 点击「发送到设备」
  async function setupSend(wrapper: ReturnType<typeof mount>) {
    useDevices().devices.value = [{
      id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
      latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
      reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
    }]
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()
    const sendBtn = wrapper.findAll('button').find(b => b.text().includes('发送到设备'))!
    await sendBtn.trigger('click')
    await flushPromises()
  }

  it('批量发送：勾选设备后向 send_image_to_device 透传参数并汇总提示', async () => {
    // mock 目录弹窗（组件会 await confirm 的结果）
    const confirmSpy = vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    const sendMock = vi.fn().mockResolvedValue({ device_id: 'dev1', success: true, path: null, error: null })
    ;(window as any).pywebview.api.send_image_to_device = sendMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await setupSend(wrapper)

    expect(confirmSpy).toHaveBeenCalled()
    // 透传 device_id / img_id / target_dir / overwrite(false 默认不覆盖)
    expect(sendMock).toHaveBeenCalledWith('dev1', '1', '/sdcard/AutoJS6/images', false)
    // 汇总提示按传输份数计数（1 张 × 1 台 = 1 份）
    expect(document.body.textContent).toContain('已发送 1/1 份到设备')
  })

  it('记忆目录作为默认值透传', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'send-image-target-dir': '/sdcard/mem' })
    const sendMock = vi.fn().mockResolvedValue({ device_id: 'dev1', success: true, path: null, error: null })
    ;(window as any).pywebview.api.send_image_to_device = sendMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await setupSend(wrapper)

    expect(sendMock).toHaveBeenCalledWith('dev1', '1', '/sdcard/mem', false)
  })

  it('无记忆时默认 /sdcard/AutoJS6/images', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    const sendMock = vi.fn().mockResolvedValue({ device_id: 'dev1', success: true, path: null, error: null })
    ;(window as any).pywebview.api.send_image_to_device = sendMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await setupSend(wrapper)

    expect(sendMock).toHaveBeenCalledWith('dev1', '1', '/sdcard/AutoJS6/images', false)
  })

  it('确认后调用 set_remembered_path 写目录与覆盖选择', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'send-image-target-dir': '/sdcard/test' })
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await setupSend(wrapper)

    expect(setMock).toHaveBeenCalledWith('send-image-target-dir', '/sdcard/test')
    expect(setMock).toHaveBeenCalledWith('image-send-overwrite', '0')
  })

  it('非法目录不调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'send-image-target-dir': 'sdcard' })
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await setupSend(wrapper)

    expect(setMock).not.toHaveBeenCalled()
  })

  it('记忆覆盖=1 时透传 overwrite=true 并写回 1', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({
      'send-image-target-dir': '/sdcard/test',
      'image-send-overwrite': '1',
    })
    const sendMock = vi.fn().mockResolvedValue({ device_id: 'dev1', success: true, path: null, error: null })
    ;(window as any).pywebview.api.send_image_to_device = sendMock
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await setupSend(wrapper)

    expect(sendMock).toHaveBeenCalledWith('dev1', '1', '/sdcard/test', true)
    expect(setMock).toHaveBeenCalledWith('image-send-overwrite', '1')
  })

  it('get_remembered_path 失败时用默认目录与默认不覆盖', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = vi.fn().mockRejectedValue(new Error('db error'))
    const sendMock = vi.fn().mockResolvedValue({ device_id: 'dev1', success: true, path: null, error: null })
    ;(window as any).pywebview.api.send_image_to_device = sendMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await setupSend(wrapper)

    expect(sendMock).toHaveBeenCalledWith('dev1', '1', '/sdcard/AutoJS6/images', false)
  })

  it('set_remembered_path 失败不阻塞发送', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'send-image-target-dir': '/sdcard/test' })
    ;(window as any).pywebview.api.set_remembered_path = vi.fn().mockRejectedValue(new Error('db error'))
    const sendMock = vi.fn().mockResolvedValue({ device_id: 'dev1', success: true, path: null, error: null })
    ;(window as any).pywebview.api.send_image_to_device = sendMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await setupSend(wrapper)

    expect(sendMock).toHaveBeenCalled()
  })
})
```

- [ ] **步骤 3：运行前端测试**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：全部 PASS

- [ ] **步骤 4：提交**

```bash
git add frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts
git commit -m "feat: 照片发送弹窗支持覆盖同名文件选项并记忆"
```

## 任务 7：全量验证

**文件：** 无

- [ ] **步骤 1：后端全量测试**

运行：`python -m pytest -v`
预期：全部 PASS（含新增 overwrite 测试）

- [ ] **步骤 2：前端全量测试 + 类型检查**

运行：`cd frontend && npm test`
预期：全部 PASS

运行：`cd frontend && npx vue-tsc --noEmit`
预期：退出码 0

- [ ] **步骤 3：设备端部署（需要真实设备，由用户执行）**

```bash
python deploy_server.py <设备名>
```

- [ ] **步骤 4：真机验证三条路径（由用户执行）**

1. 不勾选覆盖：同名文件自动改名（`test_1.png`），原文件保留
2. 勾选覆盖：同名文件内容被替换，目录无 `.tmp` 残留
3. 传输中途中断（手动断开设备）：原文件完好

## 自检记录

- **规格覆盖度：** 规格 4 节（设备端 / PC 透传 4 层 / 前端 2 弹窗 + 记忆 / 测试）分别对应任务 1、任务 2+3、任务 5+6+4、任务 2+3+5+6+7；错误处理（tmp 清理、rename 失败、记忆失败不阻塞）在任务 1 步骤 3、任务 5/6 组件代码中落实。无遗漏。
- **占位符扫描：** 无 TODO/待定；每步含完整代码或精确命令。
- **类型一致性：** 参数名统一 `overwrite: bool = False`（Python）/ `overwrite?: boolean`（TS）；settings key 统一 `file-upload-overwrite` / `image-send-overwrite`；`get_remembered_path`/`set_remembered_path` 签名沿用现有实现。
