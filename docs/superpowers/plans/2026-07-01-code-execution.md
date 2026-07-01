# AutoJS 代码执行模块实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 实现脚本管理（文件存储）和多设备代码执行功能，替换 WorkArea "代码" tab 占位符。

**架构：** 后端 `ScriptAPI` 类管理 `~/.autojs-helper/scripts/` 目录下的 .js 文件，并通过 `DeviceConnection.exec_script()` 执行代码。前端 4 个新组件（CodeModule、ScriptList、ScriptEditor、OutputConsole）组成代码 tab。

**技术栈：** Python + pywebview（后端），Vue 3 + Element Plus + highlight.js（前端）

---

### 任务 1：后端 ScriptAPI — 脚本文件 CRUD

**文件：**
- 创建：`app/script_api.py`
- 测试：`tests/test_script_api.py`

- [ ] **步骤 1：编写 ScriptAPI 脚本 CRUD 测试**

```python
"""ScriptAPI 脚本管理 + 代码执行测试"""

import os
import tempfile
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import time

import pytest

from app.script_api import ScriptAPI


class TestScriptCRUD:
    """脚本文件 CRUD 测试"""

    @pytest.fixture
    def script_dir(self):
        with tempfile.TemporaryDirectory() as d:
            yield d

    @pytest.fixture
    def api(self, script_dir):
        return ScriptAPI(script_dir=script_dir)

    def test_list_empty(self, api):
        assert api.script_list() == []

    def test_save_and_list(self, api):
        api.script_save("test.js", "console.log('hello')")
        lst = api.script_list()
        names = [s["name"] for s in lst]
        assert "test.js" in names

    def test_save_and_read(self, api):
        api.script_save("test.js", "console.log('hello')")
        data = api.script_read("test.js")
        assert data["name"] == "test.js"
        assert data["content"] == "console.log('hello')"

    def test_read_nonexistent(self, api):
        with pytest.raises(FileNotFoundError):
            api.script_read("nonexistent.js")

    def test_delete(self, api):
        api.script_save("test.js", "content")
        api.script_delete("test.js")
        assert api.script_list() == []

    def test_delete_nonexistent(self, api):
        api.script_delete("nonexistent.js")  # 不应抛异常

    def test_rename(self, api):
        api.script_save("old.js", "content")
        api.script_rename("old.js", "new.js")
        names = [s["name"] for s in api.script_list()]
        assert "old.js" not in names
        assert "new.js" in names
        assert api.script_read("new.js")["content"] == "content"

    def test_rename_nonexistent(self, api):
        with pytest.raises(FileNotFoundError):
            api.script_rename("nonexistent.js", "new.js")

    def test_rename_to_existing(self, api):
        """重命名到已存在的文件应自动加 (n) 后缀"""
        api.script_save("a.js", "content a")
        api.script_save("b.js", "content b")
        api.script_rename("a.js", "b.js")
        names = [s["name"] for s in api.script_list()]
        assert "a.js" not in names
        # 应该变成 b(1).js 或类似
        assert any(n.startswith("b") for n in names)
        assert "b.js" in names

    def test_save_duplicate_name(self, api):
        """保存同名文件应自动加 (n) 后缀"""
        api.script_save("test.js", "first")
        api.script_save("test.js", "second")
        names = [s["name"] for s in api.script_list()]
        assert "test.js" in names
        assert any(n.startswith("test(") for n in names)

    def test_save_path_traversal_prevention(self, api):
        """防止路径穿越攻击"""
        with pytest.raises(ValueError):
            api.script_save("../outside.js", "content")
        with pytest.raises(ValueError):
            api.script_read("../outside.js")

    def test_list_sorted_by_mtime_desc(self, api):
        import time as t
        api.script_save("old.js", "old")
        t.sleep(0.05)
        api.script_save("new.js", "new")
        lst = api.script_list()
        assert lst[0]["name"] == "new.js"

    def test_list_excludes_non_js_files(self, api):
        api.script_save("script.js", "content")
        # 直接创建非 .js 文件
        with open(os.path.join(api._script_dir, "readme.md"), "w") as f:
            f.write("# readme")
        lst = api.script_list()
        assert all(s["name"].endswith(".js") for s in lst)
```

- [ ] **步骤 2：运行测试验证失败**

```bash
cd /path/to/project && pip install pytest && pytest tests/test_script_api.py::TestScriptCRUD -v
```
预期：所有测试失败（模块不存在）

- [ ] **步骤 3：编写 ScriptAPI 脚本 CRUD 实现**

```python
"""暴露给前端 JS 的脚本管理 + 代码执行 API"""

import os
import time
from pathlib import Path
from typing import Optional


class ScriptAPI:
    """脚本管理 API，通过 window.pywebview.api 暴露给前端"""

    def __init__(self, script_dir: Optional[str] = None):
        self._script_dir = script_dir or str(Path.home() / ".autojs-helper" / "scripts")
        os.makedirs(self._script_dir, exist_ok=True)

    def _validate_name(self, name: str) -> None:
        """校验脚本名，防止路径穿越"""
        if not name.endswith(".js"):
            name += ".js"
        if ".." in name or "/" in name or "\\" in name:
            raise ValueError("非法文件名")
        return name

    def _unique_path(self, name: str) -> str:
        """生成不冲突的文件路径，同名时自动加 (n) 后缀"""
        name = self._validate_name(name)
        dst = os.path.join(self._script_dir, name)
        if not os.path.exists(dst):
            return dst
        base = name[:-3]  # 去掉 .js
        for i in range(1, 100):
            dst = os.path.join(self._script_dir, f"{base}({i}).js")
            if not os.path.exists(dst):
                return dst
        # 极低概率
        ts = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self._script_dir, f"{base}_{ts}.js")

    def script_list(self) -> list[dict]:
        """列出所有 .js 文件，按 mtime 倒序"""
        results = []
        for fname in os.listdir(self._script_dir):
            if not fname.endswith(".js"):
                continue
            fpath = os.path.join(self._script_dir, fname)
            try:
                stat = os.stat(fpath)
            except FileNotFoundError:
                continue
            results.append({
                "name": fname,
                "mtime": stat.st_mtime,
            })
        results.sort(key=lambda x: x["mtime"], reverse=True)
        for r in results:
            r["mtime"] = r["mtime"]
        return results

    def script_read(self, name: str) -> dict:
        """读取脚本文件内容"""
        name = self._validate_name(name)
        fpath = os.path.join(self._script_dir, name)
        if not os.path.isfile(fpath):
            raise FileNotFoundError(f"脚本不存在: {name}")
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()
        return {"name": name, "content": content}

    def script_save(self, name: str, content: str) -> dict:
        """写入/创建脚本文件，同名时自动加后缀"""
        name = self._validate_name(name)
        fpath = self._unique_path(name)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(content)
        return {"name": os.path.basename(fpath)}

    def script_rename(self, old_name: str, new_name: str) -> dict:
        """重命名脚本文件"""
        old_name = self._validate_name(old_name)
        new_name = self._validate_name(new_name)
        old_path = os.path.join(self._script_dir, old_name)
        if not os.path.isfile(old_path):
            raise FileNotFoundError(f"脚本不存在: {old_name}")
        new_path = self._unique_path(new_name)
        os.rename(old_path, new_path)
        return {"name": os.path.basename(new_path)}

    def script_delete(self, name: str) -> dict:
        """删除脚本文件"""
        name = self._validate_name(name)
        fpath = os.path.join(self._script_dir, name)
        if os.path.isfile(fpath):
            os.remove(fpath)
        return {}
```

- [ ] **步骤 4：运行测试验证通过**

```bash
pytest tests/test_script_api.py::TestScriptCRUD -v
```
预期：全部 PASS

- [ ] **步骤 5：Commit**

```bash
git add app/script_api.py tests/test_script_api.py
git commit -m "feat: 实现 ScriptAPI 脚本文件 CRUD"
```

---

### 任务 2：后端 ScriptAPI — 代码执行

**文件：**
- 修改：`app/script_api.py`（追加方法）
- 修改：`main.py`（追加转发）
- 测试：`tests/test_script_api.py`（追加类）

- [ ] **步骤 1：编写代码执行测试**

```python
class TestCodeExec:
    """代码执行测试，使用 mock HTTP server"""

    @pytest.fixture
    def script_dir(self):
        with tempfile.TemporaryDirectory() as d:
            yield d

    @pytest.fixture
    def api(self, script_dir):
        return ScriptAPI(script_dir=script_dir)

    def test_code_exec_success(self, api, mock_server):
        host, port, _ = mock_server
        api.add_device_connection("dev_1", host, port)
        result = api.code_exec("dev_1", "toast('hello')")
        assert result["result"] is not None
        assert "error" not in result or result["error"] is None

    def test_code_exec_device_not_found(self, api):
        with pytest.raises(ValueError, match="设备不在线或不存在"):
            api.code_exec("nonexistent", "code")

    def test_code_exec_multi(self, api, mock_server):
        host, port, _ = mock_server
        api.add_device_connection("dev_1", host, port)
        api.add_device_connection("dev_2", host, port)
        results = api.code_exec_multi(["dev_1", "dev_2"], "toast('hello')")
        assert len(results) == 2
        for r in results:
            assert r["device_id"] in ("dev_1", "dev_2")
            assert "elapsed_ms" in r


# --- Mock HTTP Server (复用 test_api.py 模式) ---

@pytest.fixture
def mock_server():
    from http.server import HTTPServer, BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/ping":
                self._send_json(200, json.dumps({"status": "ok"}).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            if self.path == "/exec":
                self._send_json(200, json.dumps({"status": "success", "result": "exec_ok"}).encode())
            else:
                self.send_response(404)
                self.end_headers()

        def _send_json(self, status, data):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield "127.0.0.1", server.server_port, server
    server.shutdown()
```

- [ ] **步骤 2：运行测试验证失败**

```bash
pytest tests/test_script_api.py::TestCodeExec -v
```
预期：FAIL（方法未实现）

- [ ] **步骤 3：追加 code_exec / code_exec_multi 实现**

在 `app/script_api.py` 的 ScriptAPI 类中追加：

```python
from app.connection import DeviceConnection

class ScriptAPI:
    # ... 原有方法 ...

    def __init__(self, script_dir: Optional[str] = None):
        self._script_dir = script_dir or str(Path.home() / ".autojs-helper" / "scripts")
        os.makedirs(self._script_dir, exist_ok=True)
        self._connections: dict[str, DeviceConnection] = {}
        self._conn_info: dict[str, dict] = {}  # device_id -> {ip, port}

    def add_device_connection(self, device_id: str, ip: str, port: int,
                                timeout: float = 5.0) -> None:
        """注册设备连接（由 _RootAPI 在 pywebview 环境下调用）"""
        conn = DeviceConnection(ip=ip, port=port, timeout=timeout)
        self._connections[device_id] = conn
        self._conn_info[device_id] = {"ip": ip, "port": port}

    def remove_device_connection(self, device_id: str) -> None:
        """移除设备连接"""
        self._connections.pop(device_id, None)
        self._conn_info.pop(device_id, None)

    def code_exec(self, device_id: str, code: str, timeout: float = 30.0) -> dict:
        """单设备执行代码"""
        conn = self._connections.get(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")
        start = time.monotonic()
        try:
            resp = conn.exec_script(code, timeout=timeout)
            elapsed = int((time.monotonic() - start) * 1000)
            info = self._conn_info.get(device_id, {})
            return {
                "device_id": device_id,
                "ip": info.get("ip", ""),
                "result": resp.get("result", ""),
                "error": resp.get("message") if resp.get("status") == "error" else None,
                "elapsed_ms": elapsed,
            }
        except ConnectionError as e:
            elapsed = int((time.monotonic() - start) * 1000)
            return {
                "device_id": device_id,
                "ip": "",
                "result": None,
                "error": str(e),
                "elapsed_ms": elapsed,
            }

    def code_exec_multi(self, device_ids: list[str], code: str,
                        timeout: float = 30.0) -> list[dict]:
        """多设备并行执行代码"""
        import concurrent.futures
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(device_ids)) as executor:
            fut_map = {
                executor.submit(self.code_exec, did, code, timeout): did
                for did in device_ids
            }
            for future in concurrent.futures.as_completed(fut_map):
                try:
                    results.append(future.result())
                except Exception as e:
                    results.append({
                        "device_id": fut_map[future],
                        "ip": "",
                        "result": None,
                        "error": str(e),
                        "elapsed_ms": 0,
                    })
        return results
```

- [ ] **步骤 4：修改 main.py _RootAPI 追加转发**

在 `main.py` 的 `_RootAPI` 中追加：

```python
class _RootAPI:
    def __init__(self, db_path=None):
        self._device = DeviceAPI(db_path)
        self._image = ImageAPI()
        self._script = ScriptAPI()  # 新增

    # ... 已有转发 ...

    # ---- ScriptAPI 转发 ----

    def script_list(self) -> list[dict]:
        return self._script.script_list()

    def script_read(self, name: str) -> dict:
        return self._script.script_read(name)

    def script_save(self, name: str, content: str) -> dict:
        return self._script.script_save(name, content)

    def script_rename(self, old_name: str, new_name: str) -> dict:
        return self._script.script_rename(old_name, new_name)

    def script_delete(self, name: str) -> dict:
        return self._script.script_delete(name)

    def code_exec(self, device_id: str, code: str) -> dict:
        return self._script.code_exec(device_id, code)

    def code_exec_multi(self, device_ids: list[str], code: str) -> list[dict]:
        return self._script.code_exec_multi(device_ids, code)
```

在 `_RootAPI.__init__` 中注册设备连接到 ScriptAPI。pywebview 环境下，`connect_device` 后需要把连接信息同步到 ScriptAPI。最简单的方式是在 `_RootAPI` 的 `connect_device` 和 `disconnect_device` 中同步：

```python
def connect_device(self, device_id: str) -> dict:
    result = self._device.connect_device(device_id)
    dev = self._device.get_device(device_id)
    if dev:
        self._script.add_device_connection(device_id, dev["ip"], dev["port"])
    return result

def disconnect_device(self, device_id: str) -> dict:
    self._script.remove_device_connection(device_id)
    return self._device.disconnect_device(device_id)
```

注意：同步需要在 `connect_device` 成功后执行（设备信息中包含 ip/port）。

- [ ] **步骤 5：运行测试验证通过**

```bash
pytest tests/test_script_api.py::TestCodeExec -v
```
预期：全部 PASS

- [ ] **步骤 6：Commit**

```bash
git add app/script_api.py main.py tests/test_script_api.py
git commit -m "feat: 实现代码执行 API（单设备 + 多设备并行）"
```

---

### 任务 3：前端类型定义 + highlight.js 依赖

**文件：**
- 创建：`frontend/src/types/script.ts`
- 修改：`frontend/src/pywebview.d.ts`
- 修改：`frontend/package.json`

- [ ] **步骤 1：创建类型定义文件**

`frontend/src/types/script.ts`：

```typescript
/** 脚本信息 */
export interface ScriptInfo {
  name: string
  mtime: number | null
}

/** 执行输出条目 */
export interface ExecOutput {
  deviceId: string
  deviceName: string
  ip: string
  content: string
  isError: boolean
  elapsedMs: number
  timestamp: number
}

/** 控制台显示模式 */
export type ConsoleMode = 'merged' | 'split'
```

- [ ] **步骤 2：更新 pywebview.d.ts 追加新 API 类型声明**

在 `frontend/src/pywebview.d.ts` 的 `api` 接口中追加：

```typescript
// 脚本管理
script_list: () => Promise<{ name: string; mtime: number }[]>
script_read: (name: string) => Promise<{ name: string; content: string }>
script_save: (name: string, content: string) => Promise<{ name: string }>
script_rename: (old_name: string, new_name: string) => Promise<{ name: string }>
script_delete: (name: string) => Promise<{}>

// 代码执行
code_exec: (device_id: string, code: string) => Promise<{
  device_id: string; ip: string; result: string | null; error: string | null; elapsed_ms: number
}>
code_exec_multi: (device_ids: string[], code: string) => Promise<{
  device_id: string; ip: string; result: string | null; error: string | null; elapsed_ms: number
}[]>
```

- [ ] **步骤 3：安装 highlight.js 依赖**

```bash
cd frontend && npm install highlight.js
```

- [ ] **步骤 4：Commit**

```bash
git add frontend/src/types/script.ts frontend/src/pywebview.d.ts frontend/package.json
git commit -m "feat: 添加脚本类型定义和 highlight.js 依赖"
```

---

### 任务 4：前端 ScriptList.vue

**文件：**
- 创建：`frontend/src/components/ScriptList.vue`

- [ ] **步骤 1：创建 ScriptList.vue**

```vue
<template>
  <div class="script-list">
    <div class="list-header">
      <el-input
        v-model="search"
        placeholder="搜索脚本"
        size="small"
        clearable
        prefix-icon="Search"
      />
    </div>

    <div class="list-body">
      <div
        class="script-item temp"
        :class="{ active: current === '__temp__' }"
        @click="$emit('select', '__temp__')"
      >
        <span class="item-icon">📄</span>
        <span class="item-name">临时脚本</span>
      </div>

      <el-divider class="list-divider" />

      <div
        v-for="s in filteredScripts"
        :key="s.name"
        class="script-item"
        :class="{ active: current === s.name }"
        @click="$emit('select', s.name)"
        @contextmenu.prevent="openContextMenu($event, s.name)"
      >
        <span class="item-icon">📄</span>
        <span class="item-name">{{ s.name }}</span>
      </div>

      <div v-if="filteredScripts.length === 0 && search" class="empty-hint">
        无匹配脚本
      </div>
    </div>

    <div class="list-footer">
      <el-button size="small" type="primary" plain @click="$emit('create')">
        + 新建脚本
      </el-button>
    </div>

    <!-- 右键菜单 -->
    <teleport to="body">
      <div
        v-if="ctxMenu.visible"
        class="ctx-menu"
        :style="{ top: ctxMenu.y + 'px', left: ctxMenu.x + 'px' }"
        @click.stop
      >
        <div class="ctx-item" @click="startRename">重命名</div>
        <div class="ctx-item danger" @click="confirmDelete">删除</div>
      </div>
    </teleport>

    <!-- 重命名对话框 -->
    <el-dialog
      v-model="renameDialog.visible"
      title="重命名脚本"
      width="360px"
      :close-on-click-modal="false"
    >
      <el-input
        v-model="renameDialog.name"
        placeholder="输入新名称"
        @keyup.enter="doRename"
      />
      <template #footer>
        <el-button @click="renameDialog.visible = false">取消</el-button>
        <el-button type="primary" @click="doRename">确认</el-button>
      </template>
    </el-dialog>

    <!-- 删除确认 -->
    <el-popconfirm
      v-if="deleteTarget"
      :title="`确认删除「${deleteTarget}」？`"
      confirm-button-text="删除"
      @confirm="doDelete"
      @cancel="deleteTarget = null"
      :visible="deleteTarget !== null"
    >
      <template #reference>
        <span style="display:none"></span>
      </template>
    </el-popconfirm>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from 'vue'
import type { ScriptInfo } from '@/types/script'

const props = defineProps<{
  scripts: ScriptInfo[]
  current: string | null
}>()

const emit = defineEmits<{
  select: [name: string]
  create: []
  rename: [oldName: string, newName: string]
  delete: [name: string]
}>()

const search = ref('')

const filteredScripts = computed(() => {
  if (!search.value) return props.scripts
  const q = search.value.toLowerCase()
  return props.scripts.filter(s => s.name.toLowerCase().includes(q))
})

// ---- 右键菜单 ----
const ctxMenu = ref<{ visible: boolean; x: number; y: number }>({ visible: false, x: 0, y: 0 })
const ctxTarget = ref<string | null>(null)

function openContextMenu(e: MouseEvent, name: string) {
  ctxTarget.value = name
  ctxMenu.value = { visible: true, x: e.clientX, y: e.clientY }
}

function closeCtxMenu() {
  ctxMenu.value = { visible: false }
}

onMounted(() => document.addEventListener('click', closeCtxMenu))
onUnmounted(() => document.removeEventListener('click', closeCtxMenu))

// ---- 重命名 ----
const renameDialog = ref<{ visible: boolean; name: string }>({ visible: false, name: '' })

function startRename() {
  renameDialog.value = { visible: true, name: ctxTarget.value || '' }
  ctxMenu.value.visible = false
}

function doRename() {
  if (renameDialog.value.name && ctxTarget.value && renameDialog.value.name !== ctxTarget.value) {
    emit('rename', ctxTarget.value, renameDialog.value.name)
  }
  renameDialog.value.visible = false
}

// ---- 删除 ----
const deleteTarget = ref<string | null>(null)

function confirmDelete() {
  deleteTarget.value = ctxTarget.value
  ctxMenu.value.visible = false
}

function doDelete() {
  if (deleteTarget.value) {
    emit('delete', deleteTarget.value)
  }
  deleteTarget.value = null
}
</script>

<style scoped>
.script-list {
  width: 240px;
  border-right: 1px solid var(--el-border-color-light);
  display: flex;
  flex-direction: column;
  background: var(--el-bg-color);
  height: 100%;
}

.list-header {
  padding: 8px;
  flex-shrink: 0;
}

.list-body {
  flex: 1;
  overflow-y: auto;
  padding: 4px 0;
}

.script-item {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  cursor: pointer;
  font-size: 13px;
  gap: 6px;
}

.script-item:hover {
  background: var(--el-fill-color-light);
}

.script-item.active {
  background: var(--el-color-primary-light-9);
  color: var(--el-color-primary);
}

.script-item.temp {
  border-bottom: none;
}

.item-icon {
  flex-shrink: 0;
  font-size: 14px;
}

.item-name {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.list-divider {
  margin: 4px 0;
}

.list-footer {
  padding: 8px;
  flex-shrink: 0;
  text-align: center;
}

.list-footer .el-button {
  width: 100%;
}

.empty-hint {
  padding: 12px;
  text-align: center;
  color: var(--el-text-color-disabled);
  font-size: 12px;
}

.ctx-menu {
  position: fixed;
  z-index: 9999;
  background: var(--el-bg-color-overlay);
  border: 1px solid var(--el-border-color-light);
  border-radius: 4px;
  box-shadow: var(--el-box-shadow-light);
  padding: 4px 0;
  min-width: 120px;
}

.ctx-item {
  padding: 6px 16px;
  cursor: pointer;
  font-size: 13px;
}

.ctx-item:hover {
  background: var(--el-fill-color-light);
}

.ctx-item.danger {
  color: var(--el-color-danger);
}
</style>
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/components/ScriptList.vue frontend/src/types/script.ts
git commit -m "feat: 实现 ScriptList 组件"
```

---

### 任务 5：前端 ScriptEditor.vue

**文件：**
- 创建：`frontend/src/components/ScriptEditor.vue`

- [ ] **步骤 1：创建 ScriptEditor.vue**

```vue
<template>
  <div class="script-editor">
    <div class="editor-header">
      <span class="file-name">{{ isTemp ? '临时脚本' : fileName }}</span>
      <span v-if="!isTemp" class="save-status" :class="{ dirty: isDirty }">
        {{ isDirty ? '⚠️ 未保存' : '💾 已保存' }}
      </span>
    </div>

    <div class="editor-body">
      <textarea
        ref="textareaRef"
        class="code-textarea"
        :value="content"
        @input="onInput"
        @keydown="onKeydown"
        placeholder="// 在此输入 AutoJS 代码..."
        spellcheck="false"
      ></textarea>
    </div>

    <div class="editor-footer">
      <el-select
        v-model="selectedDeviceIds"
        multiple
        placeholder="选择设备"
        class="device-select"
        :collapse-tags="true"
        collapse-tags-tooltip
      >
        <el-option
          v-for="d in onlineDevices"
          :key="d.id"
          :label="`${d.name} (${d.ip})`"
          :value="d.id"
        />
      </el-select>

      <el-button
        type="primary"
        :disabled="selectedDeviceIds.length === 0 || !content"
        @click="doExec"
      >
        ▶ 执行
      </el-button>

      <el-button
        v-if="!isTemp"
        :disabled="!isDirty"
        @click="doSave"
      >
        💾 保存
      </el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, nextTick } from 'vue'
import type { DeviceInfo } from '@/types/device'

const props = defineProps<{
  fileName: string | null
  content: string
  isTemp: boolean
  isDirty: boolean
  onlineDevices: DeviceInfo[]
}>()

const emit = defineEmits<{
  save: []
  execute: [deviceIds: string[], code: string]
  'update:content': [value: string]
}>()

const textareaRef = ref<HTMLTextAreaElement | null>(null)
const selectedDeviceIds = ref<string[]>([])

// 自动全选在线设备
watch(() => props.onlineDevices, (devices) => {
  if (devices.length > 0 && selectedDeviceIds.value.length === 0) {
    selectedDeviceIds.value = devices.map(d => d.id)
  }
}, { immediate: true })

function onInput(e: Event) {
  const target = e.target as HTMLTextAreaElement
  emit('update:content', target.value)
}

function onKeydown(e: KeyboardEvent) {
  if ((e.ctrlKey || e.metaKey) && e.key === 's') {
    e.preventDefault()
    doSave()
  }
  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
    e.preventDefault()
    doExec()
  }
}

function doSave() {
  if (!props.isTemp) emit('save')
}

function doExec() {
  if (selectedDeviceIds.value.length === 0 || !props.content) return
  emit('execute', selectedDeviceIds.value, props.content)
}

// 当切换到新脚本时聚焦编辑器
watch(() => props.fileName, () => {
  nextTick(() => textareaRef.value?.focus())
})
</script>

<style scoped>
.script-editor {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.editor-header {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  border-bottom: 1px solid var(--el-border-color-light);
  gap: 8px;
  flex-shrink: 0;
}

.file-name {
  font-weight: 600;
  font-size: 13px;
}

.save-status {
  font-size: 12px;
  color: var(--el-text-color-disabled);
}

.save-status.dirty {
  color: var(--el-color-warning);
}

.editor-body {
  flex: 1;
  position: relative;
}

.code-textarea {
  width: 100%;
  height: 100%;
  border: none;
  outline: none;
  resize: none;
  padding: 12px;
  font-family: 'Cascadia Code', 'Fira Code', 'JetBrains Mono', 'Consolas', monospace;
  font-size: 13px;
  line-height: 1.6;
  tab-size: 2;
  background: var(--el-bg-color);
  color: var(--el-text-color-primary);
}

.code-textarea::placeholder {
  color: var(--el-text-color-disabled);
}

.editor-footer {
  display: flex;
  align-items: center;
  padding: 8px 12px;
  border-top: 1px solid var(--el-border-color-light);
  gap: 8px;
  flex-shrink: 0;
}

.device-select {
  flex: 1;
  min-width: 0;
}
</style>
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/components/ScriptEditor.vue
git commit -m "feat: 实现 ScriptEditor 组件"
```

---

### 任务 6：前端 OutputConsole.vue

**文件：**
- 创建：`frontend/src/components/OutputConsole.vue`

- [ ] **步骤 1：创建 OutputConsole.vue**

```vue
<template>
  <div class="output-console">
    <div class="console-toolbar">
      <span class="console-title">输出控制台</span>

      <el-select v-model="mode" size="small" style="width: 110px">
        <el-option label="合并" value="merged" />
        <el-option label="分设备" value="split" />
      </el-select>

      <el-button size="small" text @click="autoScroll = !autoScroll">
        <span :style="{ opacity: autoScroll ? 1 : 0.5 }">⬇ 自动滚动</span>
      </el-button>

      <el-button size="small" text @click="doClear">清空</el-button>

      <span v-if="progress.visible" class="progress-text">
        执行中... {{ progress.done }}/{{ progress.total }}
      </span>
    </div>

    <div ref="outputRef" class="console-body">
      <!-- 合并模式 -->
      <template v-if="mode === 'merged'">
        <div v-for="(entry, i) in outputs" :key="i" class="output-entry">
          <div class="entry-header" :class="{ error: entry.isError }">
            ── {{ entry.deviceName }} ({{ entry.ip }}) ──
            <span class="entry-elapsed">{{ entry.elapsedMs }}ms</span>
          </div>
          <pre class="entry-content" :class="{ error: entry.isError }">{{ entry.content }}</pre>
        </div>
      </template>

      <!-- 分设备模式 -->
      <template v-else>
        <el-tabs v-model="activeDevice">
          <el-tab-pane
            v-for="group in groupedOutputs"
            :key="group.deviceId"
            :label="group.deviceName"
            :name="group.deviceId"
          >
            <div v-for="(entry, i) in group.entries" :key="i" class="output-entry">
              <pre class="entry-content" :class="{ error: entry.isError }">{{ entry.content }}</pre>
            </div>
            <div v-if="group.entries.length === 0" class="empty-hint">暂无输出</div>
          </el-tab-pane>
        </el-tabs>
      </template>

      <div v-if="outputs.length === 0" class="empty-hint">暂无输出，执行代码后将显示在这里</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick } from 'vue'
import type { ExecOutput, ConsoleMode } from '@/types/script'

const props = defineProps<{
  outputs: ExecOutput[]
  progress: { visible: boolean; done: number; total: number }
}>()

const emit = defineEmits<{
  clear: []
}>()

const mode = ref<ConsoleMode>('merged')
const autoScroll = ref(true)
const outputRef = ref<HTMLElement | null>(null)
const activeDevice = ref<string>('')

const groupedOutputs = computed(() => {
  const map = new Map<string, { deviceId: string; deviceName: string; entries: ExecOutput[] }>()
  for (const entry of props.outputs) {
    if (!map.has(entry.deviceId)) {
      map.set(entry.deviceId, { deviceId: entry.deviceId, deviceName: entry.deviceName, entries: [] })
    }
    map.get(entry.deviceId)!.entries.push(entry)
  }
  return Array.from(map.values())
})

// 自动滚动到底部
watch(() => props.outputs.length, () => {
  if (autoScroll.value) {
    nextTick(() => {
      const el = outputRef.value
      if (el) el.scrollTop = el.scrollHeight
    })
  }
})

// 分设备模式下自动选中第一个有输出的设备
watch(groupedOutputs, (groups) => {
  if (groups.length > 0 && !activeDevice.value) {
    activeDevice.value = groups[0].deviceId
  }
}, { immediate: true })

function doClear() {
  emit('clear')
}
</script>

<style scoped>
.output-console {
  display: flex;
  flex-direction: column;
  height: 100%;
  border-top: 1px solid var(--el-border-color-light);
}

.console-toolbar {
  display: flex;
  align-items: center;
  padding: 4px 12px;
  border-bottom: 1px solid var(--el-border-color-light);
  gap: 8px;
  flex-shrink: 0;
  background: var(--el-fill-color-blank);
}

.console-title {
  font-weight: 600;
  font-size: 13px;
  margin-right: auto;
}

.progress-text {
  font-size: 12px;
  color: var(--el-color-primary);
}

.console-body {
  flex: 1;
  overflow-y: auto;
  padding: 8px 12px;
  font-family: 'Cascadia Code', 'Fira Code', monospace;
  font-size: 12px;
  line-height: 1.5;
  background: var(--el-bg-color);
}

.output-entry {
  margin-bottom: 8px;
}

.entry-header {
  color: var(--el-text-color-secondary);
  font-size: 11px;
  margin-bottom: 2px;
}

.entry-header.error {
  color: var(--el-color-danger);
}

.entry-content {
  margin: 0;
  padding: 4px 8px;
  background: var(--el-fill-color-light);
  border-radius: 4px;
  white-space: pre-wrap;
  word-break: break-all;
}

.entry-content.error {
  background: var(--el-color-danger-light-9);
  color: var(--el-color-danger);
}

.entry-elapsed {
  float: right;
  color: var(--el-text-color-disabled);
}

.empty-hint {
  text-align: center;
  color: var(--el-text-color-disabled);
  padding: 24px;
  font-size: 12px;
}
</style>
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/components/OutputConsole.vue
git commit -m "feat: 实现 OutputConsole 组件"
```

---

### 任务 7：前端 CodeModule.vue + WorkArea 集成

**文件：**
- 创建：`frontend/src/components/CodeModule.vue`
- 修改：`frontend/src/components/WorkArea.vue`

- [ ] **步骤 1：创建 CodeModule.vue**

```vue
<template>
  <div class="code-module">
    <ScriptList
      :scripts="scripts"
      :current="currentScript"
      @select="onSelectScript"
      @create="onCreateScript"
      @rename="onRenameScript"
      @delete="onDeleteScript"
    />

    <div class="code-main">
      <div class="editor-pane">
        <ScriptEditor
          :file-name="currentScript"
          :content="editorContent"
          :is-temp="isTemp"
          :is-dirty="isDirty"
          :online-devices="onlineDevices"
          @update:content="onContentChange"
          @save="onSaveScript"
          @execute="onExecute"
        />
      </div>

      <div class="console-pane">
        <OutputConsole
          :outputs="outputs"
          :progress="execProgress"
          @clear="onClearOutput"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import ScriptList from './ScriptList.vue'
import ScriptEditor from './ScriptEditor.vue'
import OutputConsole from './OutputConsole.vue'
import type { ScriptInfo, ExecOutput } from '@/types/script'
import type { DeviceInfo } from '@/types/device'

const props = defineProps<{
  onlineDevices: DeviceInfo[]
}>()

// ---- 脚本管理 ----
const scripts = ref<ScriptInfo[]>([])
const currentScript = ref<string | null>(null)  // null = 临时脚本, name = 已保存脚本
const editorContent = ref('')
const savedContent = ref('')  // 用于比较是否修改

const isTemp = computed(() => currentScript.value === null)
const isDirty = computed(() => editorContent.value !== savedContent.value)

onMounted(() => {
  loadScripts()
})

async function loadScripts() {
  const api = window.pywebview?.api
  if (!api) return
  try {
    scripts.value = await api.script_list() as ScriptInfo[]
  } catch (e) {
    console.error('[CodeModule] 加载脚本列表失败:', e)
  }
}

function onSelectScript(name: string) {
  if (name === '__temp__') {
    currentScript.value = null
    editorContent.value = ''
    savedContent.value = ''
    return
  }
  loadScriptContent(name)
}

async function loadScriptContent(name: string) {
  const api = window.pywebview?.api
  if (!api) return
  try {
    const data = await api.script_read(name) as { name: string; content: string }
    currentScript.value = name
    editorContent.value = data.content
    savedContent.value = data.content
  } catch (e) {
    console.error('[CodeModule] 读取脚本失败:', e)
  }
}

async function onCreateScript() {
  const api = window.pywebview?.api
  if (!api) return
  try {
    const result = await api.script_save('新脚本.js', '') as { name: string }
    await loadScripts()
    loadScriptContent(result.name)
  } catch (e) {
    console.error('[CodeModule] 创建脚本失败:', e)
  }
}

function onContentChange(val: string) {
  editorContent.value = val
}

async function onSaveScript() {
  if (isTemp.value || !currentScript.value) return
  const api = window.pywebview?.api
  if (!api) return
  try {
    await api.script_save(currentScript.value, editorContent.value)
    savedContent.value = editorContent.value
    await loadScripts()  // 刷新列表（可能因重名导致文件名变化）
  } catch (e) {
    console.error('[CodeModule] 保存脚本失败:', e)
  }
}

async function onRenameScript(oldName: string, newName: string) {
  const api = window.pywebview?.api
  if (!api) return
  try {
    const result = await api.script_rename(oldName, newName) as { name: string }
    await loadScripts()
    if (currentScript.value === oldName) {
      loadScriptContent(result.name)
    }
  } catch (e) {
    console.error('[CodeModule] 重命名失败:', e)
  }
}

async function onDeleteScript(name: string) {
  const api = window.pywebview?.api
  if (!api) return
  try {
    await api.script_delete(name)
    await loadScripts()
    if (currentScript.value === name) {
      // 切回临时脚本
      currentScript.value = null
      editorContent.value = ''
      savedContent.value = ''
    }
  } catch (e) {
    console.error('[CodeModule] 删除脚本失败:', e)
  }
}

// ---- 代码执行 ----
const outputs = ref<ExecOutput[]>([])
const execProgress = ref({ visible: false, done: 0, total: 0 })

async function onExecute(deviceIds: string[], code: string) {
  const api = window.pywebview?.api
  if (!api) return

  execProgress.value = { visible: true, done: 0, total: deviceIds.length }

  try {
    const results = await api.code_exec_multi(deviceIds, code) as {
      device_id: string; ip: string; result: string | null; error: string | null; elapsed_ms: number
    }[]

    for (const r of results) {
      const device = props.onlineDevices.find(d => d.id === r.device_id)
      outputs.value.push({
        deviceId: r.device_id,
        deviceName: device?.name || r.device_id,
        ip: r.ip,
        content: r.error || r.result || '(无返回)',
        isError: !!r.error,
        elapsedMs: r.elapsed_ms,
        timestamp: Date.now(),
      })
      execProgress.value.done++
    }
  } catch (e) {
    console.error('[CodeModule] 执行失败:', e)
    outputs.value.push({
      deviceId: 'system',
      deviceName: '系统',
      ip: '',
      content: `执行失败: ${e}`,
      isError: true,
      elapsedMs: 0,
      timestamp: Date.now(),
    })
    execProgress.value.done = execProgress.value.total
  }

  // 3秒后隐藏进度
  setTimeout(() => {
    execProgress.value.visible = false
  }, 3000)
}

function onClearOutput() {
  outputs.value = []
}
</script>

<style scoped>
.code-module {
  display: flex;
  height: 100%;
  overflow: hidden;
}

.code-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.editor-pane {
  flex: 55;
  min-height: 0;
}

.console-pane {
  flex: 45;
  min-height: 0;
}
</style>
```

- [ ] **步骤 2：修改 WorkArea.vue 替换代码 tab 占位符**

将 WorkArea.vue 中的代码 tab 占位符替换为 CodeModule，并传入在线设备列表：

```vue
<template>
  <div class="work-area">
    <el-tabs v-model="activeTab" class="work-tabs">
      <el-tab-pane label="图像" name="image">
        <ImageModule />
      </el-tab-pane>
      <el-tab-pane label="代码" name="code">
        <CodeModule :online-devices="onlineDevices" />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import ImageModule from './ImageModule.vue'
import CodeModule from './CodeModule.vue'
import type { DeviceInfo } from '@/types/device'

defineProps<{
  onlineDevices: DeviceInfo[]
}>()

const activeTab = ref('image')
</script>
```

注意：需要更新 DevicePanel.vue 中传给 WorkArea 的 props，追加 `:online-devices="..."`。
在 DevicePanel.vue 中找到 `<WorkArea>` 调用处，追加 `:online-devices="devices.filter(d => d.status === 'online')"`。

- [ ] **步骤 3：Commit**

```bash
git add frontend/src/components/CodeModule.vue frontend/src/components/WorkArea.vue
git commit -m "feat: 实现 CodeModule 并集成到 WorkArea"
```

---

### 任务 8：端到端验证

- [ ] **步骤 1：前端构建检查**

```bash
cd frontend && npx vue-tsc --noEmit
```
预期：无类型错误

```bash
cd frontend && npx vite build
```
预期：构建成功

- [ ] **步骤 2：后端测试**

```bash
pytest tests/ -v
```
预期：全部 PASS

- [ ] **步骤 3：Commit 最终调整**

```bash
git add -A
git commit -m "chore: 修复类型检查问题并完成集成"
```
