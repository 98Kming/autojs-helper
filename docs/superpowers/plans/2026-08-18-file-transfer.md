# PC→设备任意文件传输 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。
>
> 注意：按全局 CLAUDE.md 规则，每次 commit 前必须向用户展示变更摘要，获得确认后才提交。

**目标：** 支持从 PC 选择任意本地文件（多选）上传到 AutoJS 设备指定目录，UI 入口在设备详情面板。

**架构：** 后端新建 `FileTransferAPI`（依赖注入 ScriptAPI 拿设备连接池），复用现有 `DeviceConnection.upload_file` 与设备端 `POST /upload`（设备端零改动）；`_RootAPI` 转发；前端 DeviceDetail.vue 加"传输文件"按钮，ElMessageBox 输入目标目录后调用 `api.upload_files`。

**技术栈：** Python 3 + pywebview（后端）、Vue3 + Element Plus + vitest（前端）、pytest（后端测试）。

---

## 文件结构

| 文件 | 职责 | 操作 |
|---|---|---|
| `app/script_api.py` | 新增公开方法 `get_connection(device_id)` | 修改 |
| `app/file_api.py` | 新建 `FileTransferAPI`：弹框多选 + 逐文件上传 + 结果汇总 | 创建 |
| `main.py` | `_RootAPI.__init__` 组装 + `upload_files` 转发方法 | 修改 |
| `tests/test_script_api.py` | `get_connection` 测试 | 修改 |
| `tests/test_file_api.py` | FileTransferAPI 测试（成功/部分失败/取消/空目录/不在线） | 创建 |
| `tests/test_root_api.py` | `_RootAPI.upload_files` 转发层测试 | 修改 |
| `frontend/src/pywebview.d.ts` | `upload_files` 类型声明 | 修改 |
| `frontend/src/components/DeviceDetail.vue` | "传输文件"按钮 + 目录输入弹窗 + 结果提示 | 修改 |
| `frontend/src/components/DeviceDetail.test.ts` | DeviceDetail 组件测试 | 创建 |

---

### 任务 1：ScriptAPI 新增 `get_connection` 公开方法

**文件：**
- 修改：`app/script_api.py`（`remove_device_connection` 方法之后）
- 测试：`tests/test_script_api.py`

- [ ] **步骤 1：编写失败的测试**

在 `tests/test_script_api.py` 末尾追加：

```python
class TestGetConnection:
    """get_connection 公开方法测试（FileTransferAPI 依赖它拿连接）"""

    def test_get_connection_registered(self, api):
        """注册连接后返回 DeviceConnection"""
        api.add_device_connection("dev1", "1.1.1.1", 9319)
        conn = api.get_connection("dev1")
        assert conn is not None
        assert conn.ip == "1.1.1.1"

    def test_get_connection_missing_returns_none(self, api):
        """未注册连接返回 None 而非抛异常"""
        assert api.get_connection("nope") is None

    def test_get_connection_after_remove(self, api):
        """移除连接后返回 None"""
        api.add_device_connection("dev1", "1.1.1.1", 9319)
        api.remove_device_connection("dev1")
        assert api.get_connection("dev1") is None
```

（`api` fixture 已存在于该文件顶部的 `TestScriptCRUD` 类中：`ScriptAPI(script_dir=临时目录)`。若测试类独立放置，需自行定义 fixture。）

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_script_api.py -v -k GetConnection`
预期：FAIL，`AttributeError: 'ScriptAPI' object has no attribute 'get_connection'`

- [ ] **步骤 3：编写最少实现代码**

在 `app/script_api.py` 的 `remove_device_connection` 方法（约 122 行）之后追加：

```python
    def get_connection(self, device_id: str) -> Optional[DeviceConnection]:
        """返回设备连接，不存在时返回 None"""
        return self._connections.get(device_id)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_script_api.py -v -k GetConnection`
预期：PASS（3 passed）

- [ ] **步骤 5：Commit**

```bash
git add app/script_api.py tests/test_script_api.py
git commit -m "feat: ScriptAPI 新增 get_connection 公开方法"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 2：FileTransferAPI 核心（弹框多选 + 逐文件上传）

**文件：**
- 创建：`app/file_api.py`
- 测试：`tests/test_file_api.py`

- [ ] **步骤 1：编写失败的测试**

创建 `tests/test_file_api.py`：

```python
"""FileTransferAPI 测试

mock 文件对话框与 DeviceConnection.upload_file，不依赖真实设备。
"""

import tempfile
from unittest import mock

import pytest

from app.file_api import FileTransferAPI
from app.script_api import ScriptAPI


@pytest.fixture
def api_pair():
    """返回 (file_api, script_api)，script_api 持有 mock 连接"""
    with tempfile.TemporaryDirectory() as d:
        script_api = ScriptAPI(script_dir=d)
        file_api = FileTransferAPI(script_api)
        yield file_api, script_api


def _register_conn(script_api, device_id="dev1", upload_result=None):
    conn = mock.Mock()
    if upload_result is not None:
        conn.upload_file.return_value = upload_result
    script_api._connections[device_id] = conn
    return conn


class TestUploadFiles:
    def test_upload_success_multiple(self, api_pair, tmp_path):
        """多文件全部上传成功，results 含 name/size/path"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/sdcard/Download/a.js"})
        f1 = tmp_path / "a.js"
        f1.write_bytes(b"hello" * 10)
        f2 = tmp_path / "b.txt"
        f2.write_bytes(b"world")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f1), str(f2))

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is True
        assert result["cancelled"] is False
        assert result["reason"] is None
        assert len(result["results"]) == 2
        assert result["results"][0] == {
            "name": "a.js", "size": 50, "path": "/sdcard/Download/a.js", "error": None,
        }
        assert result["results"][1]["name"] == "b.txt"
        assert conn.upload_file.call_count == 2
        # data 参数是文件原始字节
        assert conn.upload_file.call_args_list[0][0] == ("/sdcard/Download", "a.js", b"hello" * 10)

    def test_upload_partial_failure(self, api_pair, tmp_path):
        """单文件失败不中断后续文件，success=false，results 含 error"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api)
        conn.upload_file.side_effect = [
            {"success": False, "path": None, "error": "创建目录失败"},
            {"success": True, "path": "/sdcard/Download/ok.txt"},
        ]
        f1 = tmp_path / "fail.txt"
        f1.write_bytes(b"x")
        f2 = tmp_path / "ok.txt"
        f2.write_bytes(b"y")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f1), str(f2))

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert result["results"][0]["error"] == "创建目录失败"
        assert result["results"][1]["error"] is None
        assert result["results"][1]["path"] == "/sdcard/Download/ok.txt"

    def test_upload_connection_error(self, api_pair, tmp_path):
        """ConnectionError 记录到 results 而不中断"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api)
        conn.upload_file.side_effect = ConnectionError("upload 超时")
        f1 = tmp_path / "a.js"
        f1.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f1),)

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert "超时" in result["results"][0]["error"]

    def test_cancelled_dialog(self, api_pair):
        """用户取消文件选择 → cancelled=true"""
        file_api, script_api = api_pair
        _register_conn(script_api)
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = None

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert result["cancelled"] is True
        assert result["results"] == []

    def test_empty_target_dir(self, api_pair):
        """目标目录为空 → 返回 reason 错误，不弹对话框"""
        file_api, script_api = api_pair
        _register_conn(script_api)
        with mock.patch("app.file_api.webview") as mock_webview:
            result = file_api.upload_files("dev1", "  ")

        assert result["success"] is False
        assert "目录" in result["reason"]
        mock_webview.windows[0].create_file_dialog.assert_not_called()

    def test_device_offline_raises(self, api_pair):
        """设备不在线 → ValueError"""
        file_api, _ = api_pair
        with pytest.raises(ValueError, match="不在线或不存在"):
            file_api.upload_files("nope", "/sdcard/Download")

    def test_file_missing_skips(self, api_pair, tmp_path):
        """选中的文件不存在 → 记录 error 不中断"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/x/y.js"})
        ghost = tmp_path / "ghost.js"
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(ghost),)

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert result["results"][0]["error"] == "文件不存在"
        conn.upload_file.assert_not_called()
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_file_api.py -v`
预期：FAIL，`ModuleNotFoundError: No module named 'app.file_api'`

- [ ] **步骤 3：编写实现代码**

创建 `app/file_api.py`：

```python
"""PC→设备任意文件传输 API"""

import os

import webview

from app.script_api import ScriptAPI


class FileTransferAPI:
    """选择 PC 本地任意文件上传到设备，通过 ScriptAPI 获取设备连接"""

    def __init__(self, script_api: ScriptAPI):
        self._script = script_api

    def _pick_files(self):
        """弹出系统文件对话框多选文件，取消返回 None"""
        try:
            return webview.windows[0].create_file_dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
            )
        except Exception:
            # fallback: tkinter
            import tkinter.filedialog
            from tkinter import Tk
            root = Tk()
            root.withdraw()
            file_paths = tkinter.filedialog.askopenfilenames(title="选择要传输的文件")
            root.destroy()
            return list(file_paths) if file_paths else None

    def upload_files(self, device_id: str, target_dir: str) -> dict:
        """选择本地文件并逐个上传到设备

        Returns:
            dict: {"success", "cancelled", "reason",
                   "results": [{"name", "size", "path", "error"}]}
        """
        conn = self._script.get_connection(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")
        if not target_dir or not target_dir.strip():
            return {"success": False, "cancelled": False, "reason": "目标目录不能为空", "results": []}

        file_paths = self._pick_files()
        if not file_paths:
            return {"success": False, "cancelled": True, "reason": None, "results": []}

        results = []
        for fpath in file_paths:
            entry = {"name": os.path.basename(fpath), "size": 0, "path": None, "error": None}
            if not os.path.isfile(fpath):
                entry["error"] = "文件不存在"
                results.append(entry)
                continue
            entry["size"] = os.path.getsize(fpath)
            try:
                with open(fpath, "rb") as f:
                    data = f.read()
                resp = conn.upload_file(target_dir, entry["name"], data)
                if resp.get("success"):
                    entry["path"] = resp.get("path")
                else:
                    entry["error"] = resp.get("error") or "上传失败"
            except (ConnectionError, OSError) as e:
                entry["error"] = str(e)
            results.append(entry)

        ok_count = sum(1 for r in results if r["error"] is None)
        return {
            "success": ok_count == len(results) and len(results) > 0,
            "cancelled": False,
            "reason": None,
            "results": results,
        }
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_file_api.py -v`
预期：PASS（7 passed）

- [ ] **步骤 5：Commit**

```bash
git add app/file_api.py tests/test_file_api.py
git commit -m "feat: FileTransferAPI 任意文件上传（弹框多选 + 逐文件上传）"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 3：_RootAPI 转发层

**文件：**
- 修改：`main.py`（`__init__` + 转发方法）
- 测试：`tests/test_root_api.py`

- [ ] **步骤 1：编写失败的测试**

在 `tests/test_root_api.py` 末尾追加：

```python
class TestRootAPIUploadFiles:
    """upload_files 转发层测试"""

    def test_upload_files_forwards(self, root_api):
        """device_id/target_dir 透传到 FileTransferAPI"""
        root_api._file.upload_files = mock.Mock(return_value={
            "success": True, "cancelled": False, "reason": None,
            "results": [{"name": "a.js", "size": 10, "path": "/sdcard/a.js", "error": None}],
        })
        result = root_api.upload_files("dev1", "/sdcard/Download")
        assert result["success"] is True
        root_api._file.upload_files.assert_called_once_with("dev1", "/sdcard/Download")

    def test_upload_files_cancelled_forwarded(self, root_api):
        """取消状态原样透传"""
        root_api._file.upload_files = mock.Mock(return_value={
            "success": False, "cancelled": True, "reason": None, "results": [],
        })
        result = root_api.upload_files("dev1", "/sdcard/Download")
        assert result["cancelled"] is True
```

（`root_api` fixture 已存在于文件顶部，`_RootAPI(script_dir=d, image_dir=img_d)`）

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_root_api.py -v -k UploadFiles`
预期：FAIL，`AttributeError: '_RootAPI' object has no attribute 'upload_files'`

- [ ] **步骤 3：编写实现代码**

`main.py` 修改两处：

① `__init__`（约 27 行，`self._image_proc = ...` 之后）新增：

```python
        self._file = FileTransferAPI(self._script)
```

② import 区（约 14 行，`from app.script_api import ScriptAPI` 之后）新增：

```python
from app.file_api import FileTransferAPI
```

③ `send_image_to_device` 转发方法（约 151 行）之后新增：

```python
    def upload_files(self, device_id: str, target_dir: str) -> dict:
        # 只透传 device_id/target_dir，文件选择在 FileTransferAPI 内完成
        return self._file.upload_files(device_id, target_dir)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_root_api.py -v -k UploadFiles`
预期：PASS（2 passed）

- [ ] **步骤 5：Commit**

```bash
git add main.py tests/test_root_api.py
git commit -m "feat: _RootAPI 转发 upload_files（任意文件上传入口）"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 4：前端类型声明 + DeviceDetail UI + 组件测试

**文件：**
- 修改：`frontend/src/pywebview.d.ts`
- 修改：`frontend/src/components/DeviceDetail.vue`
- 创建：`frontend/src/components/DeviceDetail.test.ts`

- [ ] **步骤 1：编写失败的测试**

创建 `frontend/src/components/DeviceDetail.test.ts`：

```ts
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ElMessage, ElMessageBox } from 'element-plus'
import DeviceDetail from './DeviceDetail.vue'

function makeDevice(overrides: Record<string, unknown> = {}) {
  return {
    id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
    latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
    reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: false,
    ...overrides,
  }
}

describe('DeviceDetail - 传输文件', () => {
  beforeEach(() => {
    ;(window as any).pywebview = {
      api: {
        upload_files: vi.fn().mockResolvedValue({
          success: true, cancelled: false, reason: null,
          results: [{ name: 'a.js', size: 10, path: '/sdcard/Download/a.js', error: null }],
        }),
      },
    }
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  function findUploadBtn(wrapper: ReturnType<typeof mount>) {
    return wrapper.findAll('button').find(b => b.text().includes('传输文件'))
  }

  it('在线设备显示「传输文件」按钮', () => {
    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    expect(findUploadBtn(wrapper)).toBeDefined()
  })

  it('离线设备不显示「传输文件」按钮', () => {
    const wrapper = mount(DeviceDetail, { props: { device: makeDevice({ status: 'offline' }) } })
    expect(findUploadBtn(wrapper)).toBeUndefined()
  })

  it('点击后输入目录并调用 upload_files，参数透传', async () => {
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/Download' } as any)
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalled()
    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/Download')
  })

  it('全部成功时 ElMessage.success 提示数量', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/Download' } as any)
    const successSpy = vi.spyOn(ElMessage, 'success')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(successSpy).toHaveBeenCalledWith(expect.stringContaining('已传输 1 个文件'))
  })

  it('部分失败时 ElMessage.warning 提示成功/失败数量并逐条报错', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/Download' } as any)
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
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(warningSpy).toHaveBeenCalledWith(expect.stringContaining('成功 1 个，失败 1 个'))
    expect(errorSpy).toHaveBeenCalledWith('b.js: 创建目录失败')
  })

  it('取消文件选择（cancelled）时静默返回', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/Download' } as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: true, reason: null, results: [],
    })
    const successSpy = vi.spyOn(ElMessage, 'success')
    const warningSpy = vi.spyOn(ElMessage, 'warning')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(successSpy).not.toHaveBeenCalled()
    expect(warningSpy).not.toHaveBeenCalled()
  })

  it('用户取消目录输入弹窗时静默返回', async () => {
    const uploadMock = (window as any).pywebview.api.upload_files
    vi.spyOn(ElMessageBox, 'prompt').mockRejectedValue('cancel')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(uploadMock).not.toHaveBeenCalled()
  })

  it('目录不以 / 开头时提示警告且不调用 upload_files', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: 'sdcard' } as any)
    const uploadMock = (window as any).pywebview.api.upload_files
    const warningSpy = vi.spyOn(ElMessage, 'warning')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(warningSpy).toHaveBeenCalledWith(expect.stringContaining('绝对路径'))
    expect(uploadMock).not.toHaveBeenCalled()
  })
})
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/components/DeviceDetail.test.ts`
预期：FAIL（按钮不存在，交互测试全部失败）

- [ ] **步骤 3：实现 DeviceDetail.vue**

替换 `frontend/src/components/DeviceDetail.vue` 的 `<script setup>` 部分（1-30 行）为：

```vue
<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { DeviceInfo } from '@/types/device'

const props = defineProps<{ device: DeviceInfo }>()

const statusClass = computed(() => {
  switch (props.device.status) {
    case 'online': return 'success'
    case 'reconnecting': return 'warning'
    default: return 'danger'
  }
})

const statusLabel = computed(() => {
  switch (props.device.status) {
    case 'online': return '在线'
    case 'reconnecting': return '重连中'
    default: return '离线'
  }
})

const emit = defineEmits<{
  disconnect: [deviceId: string]
  reconnect: [deviceId: string]
  cancelReconnect: [deviceId: string]
  remove: [deviceId: string]
}>()

const uploading = ref(false)

async function handleUploadFiles() {
  let targetDir = ''
  try {
    const { value } = await ElMessageBox.prompt(
      '输入设备端目标目录（绝对路径）：',
      '传输文件到设备',
      {
        inputValue: '/sdcard/Download',
        confirmButtonText: '选择文件…',
        cancelButtonText: '取消',
      }
    )
    targetDir = value
  } catch {
    return // 用户取消
  }
  if (!targetDir.startsWith('/')) {
    ElMessage.warning('目录必须是绝对路径（以 / 开头）')
    return
  }
  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('传输功能需要 pywebview 环境')
    return
  }
  uploading.value = true
  try {
    const res = await api.upload_files(props.device.id, targetDir)
    if (res.cancelled) return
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
</script>
```

模板的 `.detail-actions` 中，在"断开"按钮之前加"传输文件"按钮（仅在线显示）：

```vue
      <el-button
        v-if="device.status === 'online'"
        size="small" :loading="uploading" @click="handleUploadFiles"
      >传输文件</el-button>
```

- [ ] **步骤 4：更新 pywebview.d.ts 类型声明**

在 `frontend/src/pywebview.d.ts` 的"发送到设备"区块（`send_image_to_device` 声明，约 85-88 行）之后新增：

```ts
        // 文件传输（PC→设备）
        upload_files: (device_id: string, target_dir: string) => Promise<{
          success: boolean; cancelled: boolean; reason?: string | null;
          results?: { name: string; size: number; path: string | null; error: string | null }[]
        }>
```

- [ ] **步骤 5：运行测试验证通过**

运行：`cd frontend && npx vitest run src/components/DeviceDetail.test.ts`
预期：PASS（7 passed）

- [ ] **步骤 6：前端类型检查**

运行：`cd frontend && npx vue-tsc --noEmit`
预期：无报错

- [ ] **步骤 7：Commit**

```bash
git add frontend/src/pywebview.d.ts frontend/src/components/DeviceDetail.vue frontend/src/components/DeviceDetail.test.ts
git commit -m "feat: 设备详情面板新增传输文件入口"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 5：全量验证

- [ ] **步骤 1：后端全量测试**

运行：`python -m pytest tests/ -q`
预期：全部 PASS

- [ ] **步骤 2：前端全量测试**

运行：`cd frontend && npx vitest run`
预期：全部 PASS

- [ ] **步骤 3：手动 UI 验证（需要在线设备）**

1. 启动应用：`python main.py`（前端 dev server 需先运行 `cd frontend && npm run dev`，或 `npm run build` 后直接启动）
2. 设备在线状态下，设备详情面板出现"传输文件"按钮
3. 点击 → 弹窗默认目录 `/sdcard/Download` → 确认 → 系统文件对话框多选文件
4. 上传完成后提示"已传输 N 个文件到设备"
5. 设备端验证：调用 `code_exec(device_id, "files.exists('/sdcard/Download/a.js')")` 返回 true
6. 设备端同名文件再传一次，确认自动重名（`a_1.js`）

- [ ] **步骤 4：Commit（如有调整）**

若手动验证发现问题并修复，修复后再走一次相关测试并 commit。

---

## 自检记录

- **规格覆盖度：** 设计文档各节对应任务：组件 1（FileTransferAPI）→ 任务 2；组件 2（get_connection）→ 任务 1；组件 3（_RootAPI 转发）→ 任务 3；组件 4（DeviceDetail UI）→ 任务 4；组件 5（类型声明）→ 任务 4 步骤 4；测试章节 → 任务 2/3/4 测试文件 + 任务 5 全量验证。
- **占位符扫描：** 无 TODO/待定；每个步骤含完整代码与精确命令。
- **类型一致性：** `upload_files(device_id, target_dir)` 签名在后端实现、转发层、类型声明、组件调用处一致；返回结构 `{success, cancelled, reason, results:[{name,size,path,error}]}` 四处一致。
