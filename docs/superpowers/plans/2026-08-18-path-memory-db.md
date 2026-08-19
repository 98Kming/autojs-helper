# 路径记忆迁移到数据库 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。
>
> 注意：按全局 CLAUDE.md 规则，每次 commit 前必须向用户展示变更摘要，获得确认后才提交。

**目标：** 修复应用重启后路径记忆丢失——三处路径记忆（设备端目标目录、图片发送目标目录、PC 文件对话框起始目录）统一持久化到 SQLite settings 表。

**架构：** 根因是 pywebview 6.2.1 `private_mode` 默认 True 导致 WebView2 数据目录在临时文件夹，localStorage 不持久化。方案：复用 `DeviceStore` 已有的 `settings` 表（`get_setting`/`set_setting`），`DeviceAPI` 新增 `get_remembered_path`/`set_remembered_path` 经 `_RootAPI` 转发给前端；`FileTransferAPI` 删除独立 JSON state 文件，改为注入 store。

**技术栈：** Python 3 + sqlite3 + pywebview（后端）、Vue3 + vitest（前端）、pytest（后端测试）。

---

## 文件结构

| 文件 | 职责 | 操作 |
|---|---|---|
| `app/api.py` | DeviceAPI 新增 get_remembered_path/set_remembered_path | 修改 |
| `app/file_api.py` | FileTransferAPI store 参数替换 state_path/JSON | 修改 |
| `main.py` | _RootAPI 转发两方法 + FileTransferAPI 组装传 store | 修改 |
| `tests/test_root_api.py` | 路径记忆转发 + 往返 + 内存模式测试 | 修改 |
| `tests/test_file_api.py` | fixture 改 DeviceStore；PathMemory 测试改 store | 修改 |
| `frontend/src/pywebview.d.ts` | get/set_remembered_path 类型 | 修改 |
| `frontend/src/components/DeviceDetail.vue` | localStorage → api（key `upload-target-dir`） | 修改 |
| `frontend/src/components/ImageModule.vue` | localStorage → api（key `send-image-target-dir`） | 修改 |
| `frontend/src/components/DeviceDetail.test.ts` | mock api 替换 localStorage 断言 | 修改 |
| `frontend/src/components/ImageModule.test.ts` | mock api 替换 localStorage 断言 | 修改 |

---

### 任务 1：DeviceAPI 路径记忆 + _RootAPI 转发

**文件：**
- 修改：`app/api.py`、`main.py`
- 测试：`tests/test_root_api.py`

- [ ] **步骤 1：编写失败的测试**

在 `tests/test_root_api.py` 末尾追加：

```python
@pytest.fixture
def root_api_db(tmp_path):
    """带临时 SQLite 数据库的 _RootAPI（现有 root_api 是内存模式）"""
    with tempfile.TemporaryDirectory() as d:
        with tempfile.TemporaryDirectory() as img_d:
            api = _RootAPI(db_path=str(tmp_path / "test.db"), script_dir=d, image_dir=img_d)
            yield api


class TestRememberedPath:
    """路径记忆：settings 表持久化 + 转发层"""

    def test_set_get_roundtrip(self, root_api_db):
        """set 后 get 能往返读回（真实 sqlite）"""
        root_api_db.set_remembered_path("upload-target-dir", "/sdcard/Download")
        result = root_api_db.get_remembered_path("upload-target-dir")
        assert result["key"] == "upload-target-dir"
        assert result["value"] == "/sdcard/Download"

    def test_get_missing_returns_none(self, root_api_db):
        """不存在的 key 返回 value=None"""
        result = root_api_db.get_remembered_path("nope")
        assert result["key"] == "nope"
        assert result["value"] is None

    def test_get_forwarded_to_device(self, root_api):
        """get_remembered_path 透传到 DeviceAPI"""
        root_api._device.get_remembered_path = mock.Mock(return_value={"key": "k", "value": "v"})
        result = root_api.get_remembered_path("k")
        assert result["value"] == "v"
        root_api._device.get_remembered_path.assert_called_once_with("k")

    def test_set_forwarded_to_device(self, root_api):
        """set_remembered_path 透传到 DeviceAPI"""
        root_api._device.set_remembered_path = mock.Mock(return_value={"success": True})
        result = root_api.set_remembered_path("k", "/x")
        assert result["success"] is True
        root_api._device.set_remembered_path.assert_called_once_with("k", "/x")

    def test_memory_mode_graceful(self, root_api):
        """无 db（内存模式）：get 返回 value=None，set 不抛异常"""
        assert root_api.get_remembered_path("k")["value"] is None
        assert root_api.set_remembered_path("k", "/x")["success"] is True
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_root_api.py -v -k RememberedPath`
预期：FAIL，`AttributeError: '_RootAPI' object has no attribute 'get_remembered_path'`

- [ ] **步骤 3：编写实现代码**

`app/api.py` 在 `set_selected` 方法（约 175 行）之后新增：

```python
    # ---- 路径记忆 ----

    def get_remembered_path(self, key: str) -> dict:
        """读取记住的路径，不存在返回 value=None（内存模式同样返回 None）"""
        value = self._store.get_setting(key) if self._store else None
        return {"key": key, "value": value}

    def set_remembered_path(self, key: str, path: str) -> dict:
        """写入记住的路径，内存模式或持久化失败时静默"""
        if self._store:
            self._store.set_setting(key, path)
        return {"success": True}
```

`main.py` 在 `set_selected` 转发方法（约 84 行）之后新增：

```python
    def get_remembered_path(self, key: str) -> dict:
        return self._device.get_remembered_path(key)

    def set_remembered_path(self, key: str, path: str) -> dict:
        return self._device.set_remembered_path(key, path)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_root_api.py -v`
预期：PASS（原 38 + 新 5 = 43，无回归）

- [ ] **步骤 5：Commit**

```bash
git add app/api.py main.py tests/test_root_api.py
git commit -m "feat: 路径记忆 API（DeviceAPI settings 表 + _RootAPI 转发）"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 2：FileTransferAPI 迁移到 store（删除 JSON state 文件）

**文件：**
- 修改：`app/file_api.py`、`main.py`
- 测试：`tests/test_file_api.py`

- [ ] **步骤 1：编写失败的测试（含 fixture 更新）**

修改 `tests/test_file_api.py`：

① 头部 import 区补（文件已有 `import tempfile`、`from unittest import mock`、`import pytest`；需补）：

```python
from app.store import DeviceStore
```

② `api_pair` fixture 改为注入临时 DeviceStore（替换原 state_path 版本）：

```python
@pytest.fixture
def api_pair(tmp_path):
    """返回 (file_api, script_api)，script_api 持有 mock 连接，store 为临时 DeviceStore"""
    with tempfile.TemporaryDirectory() as d:
        script_api = ScriptAPI(script_dir=d)
        store = DeviceStore(str(tmp_path / "test.db"))
        file_api = FileTransferAPI(script_api, store=store)
        yield file_api, script_api
```

③ 用新 `TestUploadFilesPathMemory` 整体替换原 `TestUploadFilesPathMemory` 类（原类基于 state.json 文件，全部改为 store）：

```python
class TestUploadFilesPathMemory:
    """记住上次文件选择目录（settings 表）"""

    def _preset(self, api_pair, directory):
        """预置 store 中的上次目录"""
        file_api, _ = api_pair
        file_api._store.set_setting("file-pick-last-dir", directory)

    def test_initial_directory_from_store(self, api_pair, tmp_path):
        """store 已有目录 → create_file_dialog 收到 directory"""
        file_api, script_api = api_pair
        self._preset(api_pair, str(tmp_path))
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True,
            directory=str(tmp_path))

    def test_no_stored_dir_no_initial_directory(self, api_pair, tmp_path):
        """store 无记录 → directory=''"""
        file_api, script_api = api_pair
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True, directory="")

    def test_stored_dir_missing_ignored(self, api_pair, tmp_path):
        """store 中目录已不存在 → 视为空，directory=''"""
        file_api, script_api = api_pair
        ghost = tmp_path / "gone"
        self._preset(api_pair, str(ghost))
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True, directory="")

    def test_selection_persists_last_dir(self, api_pair, tmp_path):
        """选择文件后 store 写入新目录（第一个文件的 dirname）"""
        file_api, script_api = api_pair
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        subdir = tmp_path / "sub"
        subdir.mkdir()
        f = subdir / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        assert file_api._store.get_setting("file-pick-last-dir") == str(subdir)

    def test_cancel_keeps_store(self, api_pair):
        """取消选择 → store 不写入"""
        file_api, script_api = api_pair
        _register_conn(script_api)
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = None
            result = file_api.upload_files("dev1", "/sdcard/Download")
        assert result["cancelled"] is True
        assert file_api._store.get_setting("file-pick-last-dir") is None
```

④ 删除原 `TestUploadFilesPathMemory` 类（含 `_make_api_with_state` 与 `test_state_top_level_not_dict`——JSON 逻辑已删除，该测试不再有意义）。

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_file_api.py -v -k PathMemory`
预期：FAIL，`TypeError: __init__() got an unexpected keyword argument 'store'`（或 fixture 构造失败）

- [ ] **步骤 3：编写实现代码**

修改 `app/file_api.py`：

① import 区删除 `import json` 与 `from pathlib import Path`（不再使用），保留 `import os`、`import webview`

② `__init__`、`_load_last_dir`、`_save_last_dir` 替换为：

```python
    def __init__(self, script_api: ScriptAPI, store=None):
        """store: DeviceStore | None，None 时路径记忆降级为空"""
        self._script = script_api
        self._store = store
        self._last_dir = self._load_last_dir()

    def _load_last_dir(self) -> str:
        """读取上次文件选择目录，目录已不存在则视为空"""
        if not self._store:
            return ""
        d = self._store.get_setting("file-pick-last-dir") or ""
        return d if d and os.path.isdir(d) else ""

    def _save_last_dir(self, d: str) -> None:
        """持久化上次文件选择目录，失败静默（store 内部已静默）"""
        if self._store:
            self._store.set_setting("file-pick-last-dir", d)
```

③ `main.py` 组装行（约 29 行）改为：

```python
        self._file = FileTransferAPI(self._script, store=self._device._store)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_file_api.py -v`
预期：PASS（原 15 - 删 1 - 原 PathMemory 5 + 新 5 = 14；全部通过）

- [ ] **步骤 5：全量回归 + Commit**

运行：`python -m pytest tests/ -q`
预期：全部 PASS

```bash
git add app/file_api.py main.py tests/test_file_api.py
git commit -m "feat: FileTransferAPI 路径记忆迁移到数据库 settings 表"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 3：前端两组件 localStorage → 后端 API

**文件：**
- 修改：`frontend/src/pywebview.d.ts`、`frontend/src/components/DeviceDetail.vue`、`frontend/src/components/ImageModule.vue`
- 测试：`frontend/src/components/DeviceDetail.test.ts`、`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：编写失败的测试**

**DeviceDetail.test.ts 改造：**

① `beforeEach` 中：删除 `localStorage.clear()`；`window.pywebview.api` mock 加两个方法：

```ts
      get_remembered_path: vi.fn().mockResolvedValue({ key: '', value: null }),
      set_remembered_path: vi.fn().mockResolvedValue({ success: true }),
```

② 用以下 4 个测试整体替换原 4 个 localStorage 测试（「prompt 默认值使用 localStorage 中上次的目录」「无 localStorage 值时 prompt 默认 /sdcard/Download」「确认目录后写回 localStorage」「非法目录不写回 localStorage」）：

```ts
  it('prompt 默认值使用 get_remembered_path 返回的目录', async () => {
    ;(window as any).pywebview.api.get_remembered_path = vi.fn()
      .mockResolvedValue({ key: 'upload-target-dir', value: '/sdcard/AutoJS6' })
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/AutoJS6' } as any)

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/AutoJS6' })
    )
  })

  it('get_remembered_path 无值时 prompt 默认 /sdcard/Download', async () => {
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/Download' } as any)

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/Download' })
    )
  })

  it('确认目录后调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/test' } as any)
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(setMock).toHaveBeenCalledWith('upload-target-dir', '/sdcard/test')
  })

  it('非法目录不调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: 'sdcard' } as any)
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(setMock).not.toHaveBeenCalled()
  })
```

**ImageModule.test.ts 改造：**

① `describe('ImageModule - 发送到设备')` 的 beforeEach（若有）或测试内 mock 加两个方法；检查文件顶部 beforeEach 的 `window.pywebview.api` mock（文件头 beforeEach 已有 send_image_to_device 等），在其加：

```ts
      get_remembered_path: vi.fn().mockResolvedValue({ key: '', value: null }),
      set_remembered_path: vi.fn().mockResolvedValue({ success: true }),
```

② 用以下 4 个测试整体替换原 4 个 localStorage 测试（「prompt 默认值使用 localStorage 中上次的目录」「无 localStorage 值时 prompt 默认 /sdcard/AutoJS6/images」「确认目录后写回 localStorage」「非法目录不写回 localStorage」）：

```ts
  it('prompt 默认值使用 get_remembered_path 返回的目录', async () => {
    ;(window as any).pywebview.api.get_remembered_path = vi.fn()
      .mockResolvedValue({ key: 'send-image-target-dir', value: '/sdcard/mem' })
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/mem' } as any)
    useDevices().devices.value = [{
      id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
      latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
      reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
    }]

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()

    const sendBtn = wrapper.findAll('button').find(b => b.text().includes('发送到设备'))!
    await sendBtn.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/mem' })
    )
  })

  it('get_remembered_path 无值时 prompt 默认 /sdcard/AutoJS6/images', async () => {
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/AutoJS6/images' } as any)
    useDevices().devices.value = [{
      id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
      latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
      reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
    }]

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()

    const sendBtn = wrapper.findAll('button').find(b => b.text().includes('发送到设备'))!
    await sendBtn.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/AutoJS6/images' })
    )
  })

  it('确认目录后调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/test' } as any)
    const setMock = (window as any).pywebview.api.set_remembered_path
    useDevices().devices.value = [{
      id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
      latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
      reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
    }]

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()

    const sendBtn = wrapper.findAll('button').find(b => b.text().includes('发送到设备'))!
    await sendBtn.trigger('click')
    await flushPromises()

    expect(setMock).toHaveBeenCalledWith('send-image-target-dir', '/sdcard/test')
  })

  it('非法目录不调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: 'sdcard' } as any)
    const setMock = (window as any).pywebview.api.set_remembered_path
    useDevices().devices.value = [{
      id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
      latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
      reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
    }]

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()

    const sendBtn = wrapper.findAll('button').find(b => b.text().includes('发送到设备'))!
    await sendBtn.trigger('click')
    await flushPromises()

    expect(setMock).not.toHaveBeenCalled()
  })
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/components/DeviceDetail.test.ts src/components/ImageModule.test.ts`
预期：FAIL（组件还在用 localStorage，api mock 新增方法不触发）

- [ ] **步骤 3：编写实现代码**

**DeviceDetail.vue**：

① 常量改为（删除原 `TARGET_DIR_KEY` 的 `autojs-helper:` 前缀）：

```ts
const UPLOAD_TARGET_DIR_KEY = 'upload-target-dir'
```

② `handleUploadFiles` 重构为（api 检查提前，get 读取记忆，set 写回）：

```ts
async function handleUploadFiles() {
  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('传输功能需要 pywebview 环境')
    return
  }
  let remembered: { key: string; value: string | null } | null = null
  try {
    remembered = await api.get_remembered_path(UPLOAD_TARGET_DIR_KEY)
  } catch { /* 读取失败用默认目录 */ }
  let targetDir = ''
  try {
    const { value } = await ElMessageBox.prompt(
      '输入设备端目标目录（绝对路径）：',
      '传输文件到设备',
      {
        inputValue: remembered?.value || '/sdcard/Download',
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
  try {
    await api.set_remembered_path(UPLOAD_TARGET_DIR_KEY, targetDir)
  } catch { /* 记忆失败不阻塞上传 */ }
  uploading.value = true
  try {
    const res = await api.upload_files(props.device.id, targetDir)
    if (res.cancelled) return
    if (res.reason) { ElMessage.error(res.reason); return }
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

**ImageModule.vue**：

① 常量改为：

```ts
const SEND_TARGET_DIR_KEY = 'send-image-target-dir'
```

② `sendImagesToDevices` 中 `let targetDir = localStorage.getItem(...) || '/sdcard/AutoJS6/images'` 改为（api 已在 1240 行获取）：

```ts
  let targetDir = '/sdcard/AutoJS6/images'
  try {
    const remembered = await api.get_remembered_path(SEND_TARGET_DIR_KEY)
    targetDir = remembered?.value || '/sdcard/AutoJS6/images'
  } catch { /* 读取失败用默认目录 */ }
```

③ `localStorage.setItem(SEND_TARGET_DIR_KEY, targetDir)` 改为：

```ts
  try {
    await api.set_remembered_path(SEND_TARGET_DIR_KEY, targetDir)
  } catch { /* 记忆失败不阻塞发送 */ }
```

**pywebview.d.ts** 在 `set_selected` 声明附近（约 91 行）新增：

```ts
        // 路径记忆
        get_remembered_path: (key: string) => Promise<{ key: string; value: string | null }>
        set_remembered_path: (key: string, path: string) => Promise<{ success: boolean }>
```

- [ ] **步骤 4：运行测试验证通过**

运行：`cd frontend && npx vitest run src/components/DeviceDetail.test.ts src/components/ImageModule.test.ts`
预期：PASS（DeviceDetail 14、ImageModule 42）

- [ ] **步骤 5：类型检查**

运行：`cd frontend && npx vue-tsc --noEmit`
预期：无报错

- [ ] **步骤 6：Commit**

```bash
git add frontend/src/pywebview.d.ts frontend/src/components/DeviceDetail.vue frontend/src/components/ImageModule.vue frontend/src/components/DeviceDetail.test.ts frontend/src/components/ImageModule.test.ts
git commit -m "feat: 路径记忆前端改用数据库 API（替换 localStorage）"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 4：全量验证

- [ ] **步骤 1：后端全量测试**

运行：`python -m pytest tests/ -q`
预期：全部 PASS

- [ ] **步骤 2：前端全量测试**

运行：`cd frontend && npx vitest run`
预期：全部 PASS

- [ ] **步骤 3：类型检查**

运行：`cd frontend && npx vue-tsc --noEmit`
预期：无报错

- [ ] **步骤 4：Commit（如有调整）**

若发现问题并修复，修复后走一遍相关测试并 commit。

---

## 自检记录

- **规格覆盖度：** 设计节 1（DeviceAPI + 转发）→ 任务 1；节 3（FileTransferAPI store）→ 任务 2；节 2（前端两组件）→ 任务 3；节 4（d.ts）→ 任务 3 步骤 3；测试节 → 任务 1/2/3 各自测试步骤；不做的事（不动 private_mode、不做 per-device）→ 未实现。
- **占位符扫描：** 无。
- **类型一致性：** key `upload-target-dir`/`send-image-target-dir`/`file-pick-last-dir` 在实现与测试一致；`get_remembered_path` 返回 `{key, value}` 在 d.ts、组件消费、测试断言一致；`FileTransferAPI(script_api, store=...)` 签名在 main.py 与测试 fixture 一致；`DeviceStore.get_setting` 返回 `str | None` 与 `remembered?.value` 空值处理一致。
- **移除项确认：** `test_state_top_level_not_dict`（JSON 逻辑已删）、`_make_api_with_state`、state.json 相关断言全部随任务 2 删除；`localStorage.clear()` 随任务 3 从两个测试文件删除。
