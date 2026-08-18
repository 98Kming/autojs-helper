# 传输文件记住上次路径 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。
>
> 注意：按全局 CLAUDE.md 规则，每次 commit 前必须向用户展示变更摘要，获得确认后才提交。

**目标：** 文件传输功能记住上次使用的设备端目标目录（前端 localStorage）与 PC 文件对话框起始目录（后端持久化 state 文件）。

**架构：** 后端 `FileTransferAPI` 新增 `state_path` 参数（默认 `~/.autojs-helper/file_transfer.json`），构造时加载上次目录，`_pick_files` 把 `initial_directory` 传给 `create_file_dialog`，选择文件后持久化；前端 DeviceDetail.vue 用 localStorage 存/读目标目录。

**技术栈：** Python 3 + pywebview（后端）、Vue3 + vitest（前端）、pytest（后端测试）。

---

## 文件结构

| 文件 | 职责 | 操作 |
|---|---|---|
| `app/file_api.py` | FileTransferAPI 加 state_path 参数 + 加载/保存上次目录 + initial_directory | 修改 |
| `tests/test_file_api.py` | 新增 5 个路径记忆测试；`api_pair` fixture 注入临时 state_path | 修改 |
| `frontend/src/components/DeviceDetail.vue` | localStorage 读/写目标目录 | 修改 |
| `frontend/src/components/DeviceDetail.test.ts` | 新增 3 个 localStorage 测试 | 修改 |

---

### 任务 1：后端 FileTransferAPI 记住文件对话框起始目录

**文件：**
- 修改：`app/file_api.py`
- 测试：`tests/test_file_api.py`

- [ ] **步骤 1：编写失败的测试（含 fixture 更新）**

修改 `tests/test_file_api.py` 的 `api_pair` fixture，注入临时 state_path（避免测试读写真实 `~/.autojs-helper/file_transfer.json`）：

```python
@pytest.fixture
def api_pair(tmp_path):
    """返回 (file_api, script_api)，script_api 持有 mock 连接"""
    with tempfile.TemporaryDirectory() as d:
        script_api = ScriptAPI(script_dir=d)
        state_path = os.path.join(d, "file_transfer.json")
        file_api = FileTransferAPI(script_api, state_path=state_path)
        yield file_api, script_api
```

在文件头部 import 区补 `import json`（若已有则跳过）。在文件末尾追加：

```python
class TestUploadFilesPathMemory:
    """记住上次文件选择目录"""

    def _make_api_with_state(self, api_pair, tmp_path, state_content=None):
        """重建 FileTransferAPI，注入 state 文件"""
        file_api, script_api = api_pair
        state_path = tmp_path / "state.json"
        if state_content is not None:
            state_path.write_text(json.dumps(state_content), encoding="utf-8")
        return FileTransferAPI(script_api, state_path=str(state_path)), state_path

    def test_initial_directory_from_state(self, api_pair, tmp_path):
        """已有 state 文件 → create_file_dialog 收到 initial_directory"""
        file_api, _ = self._make_api_with_state(api_pair, tmp_path, {"last_pick_dir": str(tmp_path)})
        _register_conn(api_pair[1], upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True,
            initial_directory=str(tmp_path))

    def test_no_state_file_no_initial_directory(self, api_pair, tmp_path):
        """无 state 文件 → initial_directory=None"""
        file_api, _ = self._make_api_with_state(api_pair, tmp_path)
        _register_conn(api_pair[1], upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True, initial_directory=None)

    def test_state_dir_missing_ignored(self, api_pair, tmp_path):
        """state 中目录已不存在 → 视为空，initial_directory=None"""
        ghost = tmp_path / "gone"
        file_api, _ = self._make_api_with_state(api_pair, tmp_path, {"last_pick_dir": str(ghost)})
        _register_conn(api_pair[1], upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True, initial_directory=None)

    def test_selection_persists_last_dir(self, api_pair, tmp_path):
        """选择文件后 state 写入新目录（第一个文件的 dirname）"""
        file_api, state_path = self._make_api_with_state(api_pair, tmp_path)
        _register_conn(api_pair[1], upload_result={"success": True, "path": "/x/a.js"})
        subdir = tmp_path / "sub"
        subdir.mkdir()
        f = subdir / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        saved = json.loads(state_path.read_text(encoding="utf-8"))
        assert saved["last_pick_dir"] == str(subdir)

    def test_cancel_keeps_state(self, api_pair, tmp_path):
        """取消选择 → 不创建/不修改 state 文件"""
        file_api, state_path = self._make_api_with_state(api_pair, tmp_path)
        _register_conn(api_pair[1])
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = None
            result = file_api.upload_files("dev1", "/sdcard/Download")
        assert result["cancelled"] is True
        assert not state_path.exists()
```

（`_register_conn` 与 `FileTransferAPI`、`ScriptAPI`、`mock`、`tempfile` 已在文件中定义/导入；新测试类需在模块级 `_register_conn` 之后定义，可直接引用）

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_file_api.py -v -k PathMemory`
预期：FAIL，`TypeError: __init__() got an unexpected keyword argument 'state_path'`

- [ ] **步骤 3：编写实现代码**

修改 `app/file_api.py`：

① import 区补：

```python
import json
from pathlib import Path
```

② `__init__` 与新增方法：

```python
    def __init__(self, script_api: ScriptAPI, state_path: str | None = None):
        self._script = script_api
        self._state_path = state_path or str(Path.home() / ".autojs-helper" / "file_transfer.json")
        self._last_dir = self._load_last_dir()

    def _load_last_dir(self) -> str:
        """读取上次文件选择目录，目录已不存在则视为空"""
        try:
            with open(self._state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            d = data.get("last_pick_dir", "")
            return d if d and os.path.isdir(d) else ""
        except (OSError, ValueError):
            return ""

    def _save_last_dir(self, d: str) -> None:
        """持久化上次文件选择目录，失败静默"""
        try:
            os.makedirs(os.path.dirname(self._state_path), exist_ok=True)
            with open(self._state_path, "w", encoding="utf-8") as f:
                json.dump({"last_pick_dir": d}, f)
        except OSError:
            pass
```

③ `_pick_files` 的 webview 调用加 `initial_directory`：

```python
        try:
            return webview.windows[0].create_file_dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
                initial_directory=self._last_dir or None,
            )
```

④ `upload_files` 中 `file_paths` 非空时更新并持久化（在取消分支之后）：

```python
        if file_paths:
            self._last_dir = os.path.dirname(str(file_paths[0]))
            self._save_last_dir(self._last_dir)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_file_api.py -v`
预期：PASS（14 passed：原 9 + 新 5）

- [ ] **步骤 5：Commit**

```bash
git add app/file_api.py tests/test_file_api.py
git commit -m "feat: 文件对话框记住上次选择目录（state 文件持久化）"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 2：前端 DeviceDetail 记住设备端目标目录（localStorage）

**文件：**
- 修改：`frontend/src/components/DeviceDetail.vue`
- 测试：`frontend/src/components/DeviceDetail.test.ts`

- [ ] **步骤 1：编写失败的测试**

修改 `frontend/src/components/DeviceDetail.test.ts`：

① 在现有 `beforeEach`（`window.pywebview` 设置之后）加 `localStorage.clear()`：

```ts
  beforeEach(() => {
    localStorage.clear()
    ;(window as any).pywebview = { ... }
  })
```

② 在 describe 末尾追加 3 个测试：

```ts
  it('prompt 默认值使用 localStorage 中上次的目录', async () => {
    localStorage.setItem('autojs-helper:upload-target-dir', '/sdcard/AutoJS6')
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

  it('无 localStorage 值时 prompt 默认 /sdcard/Download', async () => {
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

  it('确认目录后写回 localStorage', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/test' } as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: true, cancelled: false, reason: null,
      results: [{ name: 'a.js', size: 10, path: '/sdcard/test/a.js', error: null }],
    })

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(localStorage.getItem('autojs-helper:upload-target-dir')).toBe('/sdcard/test')
  })
```

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/components/DeviceDetail.test.ts`
预期：FAIL（第一个测试报 inputValue 不匹配，第三个别处也失败——因实现未读写 localStorage）

- [ ] **步骤 3：编写实现代码**

修改 `frontend/src/components/DeviceDetail.vue`：

① script 顶部（`const uploading` 之前）加常量：

```ts
const TARGET_DIR_KEY = 'autojs-helper:upload-target-dir'
```

② `handleUploadFiles` 中 prompt 的 `inputValue` 改为：

```ts
        inputValue: localStorage.getItem(TARGET_DIR_KEY) || '/sdcard/Download',
```

③ `startsWith('/')` 校验通过后（`ElMessage.warning` 分支之后、`api` 检查之前）加写回：

```ts
  localStorage.setItem(TARGET_DIR_KEY, targetDir)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`cd frontend && npx vitest run src/components/DeviceDetail.test.ts`
预期：PASS（13 passed：原 10 + 新 3）

- [ ] **步骤 5：类型检查**

运行：`cd frontend && npx vue-tsc --noEmit`
预期：无报错

- [ ] **步骤 6：Commit**

```bash
git add frontend/src/components/DeviceDetail.vue frontend/src/components/DeviceDetail.test.ts
git commit -m "feat: 传输文件记住上次目标目录（localStorage）"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 3：全量验证

- [ ] **步骤 1：后端全量测试**

运行：`python -m pytest tests/ -q`
预期：全部 PASS

- [ ] **步骤 2：前端全量测试**

运行：`cd frontend && npx vitest run`
预期：全部 PASS

- [ ] **步骤 3：Commit（如有调整）**

若发现问题并修复，修复后走一遍相关测试并 commit。

---

## 自检记录

- **规格覆盖度：** 设计文档节 1（前端 localStorage）→ 任务 2；节 2（后端 state 持久化）→ 任务 1；测试节 → 任务 1 步骤 1（5 个后端测试）+ 任务 2 步骤 1（3 个前端测试）；不做的事 → 未实现 per-device 记忆、未动 import_images。
- **占位符扫描：** 无 TODO/待定；每步含完整代码。
- **类型一致性：** `state_path` 参数、`initial_directory`、localStorage key `autojs-helper:upload-target-dir` 在实现与测试间一致；`api_pair` fixture 签名从 `api_pair()` 改为 `api_pair(tmp_path)`（pytest fixture 自动注入，现有测试调用方式 `api_pair` 不变）。
