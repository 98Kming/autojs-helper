# 传输文件记住上次路径 设计文档

日期：2026-08-18（v2：localStorage/JSON → 数据库统一持久化）

## 背景与目标

PC→设备任意文件传输功能（[2026-08-18-file-transfer-design.md](2026-08-18-file-transfer-design.md)）支持记住上次使用的路径。v1 方案用前端 localStorage（设备端目标目录）与独立 JSON 文件（PC 文件对话框起始目录）。

**发现的问题：** pywebview 6.2.1 的 `private_mode` 默认 `True`（`webview/__init__.py` `_state['private_mode'] = True`），WebView2 的 UserDataFolder 指向临时目录（`winforms.py` `init_storage` 的 `tempfile.TemporaryDirectory().name` 分支），**localStorage 应用退出即销毁**——前端记忆在重启后丢失。

**v2 目标：** 全部路径记忆统一持久化到现有 SQLite 数据库（`DeviceStore` 的 `settings` 表），消除对浏览器存储的依赖。

## 设计

### 1. 后端：复用 settings 表（key-value）

`DeviceStore` 已有 `settings` 表与 `get_setting`/`set_setting` 方法，直接复用。

**DeviceAPI（app/api.py）新增两个方法：**

```python
def get_remembered_path(self, key: str) -> dict:
    """读取记住的路径，不存在返回 value=None；内存模式（无 db）同样返回 None"""
    value = self._store.get_setting(key) if self._store else None
    return {"key": key, "value": value}

def set_remembered_path(self, key: str, path: str) -> dict:
    """写入记住的路径；内存模式静默（与 DeviceStore 持久化失败静默一致）"""
    if self._store:
        self._store.set_setting(key, path)
    return {"success": True}
```

**_RootAPI（main.py）转发：** `get_remembered_path(key)`、`set_remembered_path(key, path)` 透传给 `self._device`。

### 2. 前端：localStorage → 后端 API

**DeviceDetail.vue（设备端目标目录，key `upload-target-dir`）：**
- prompt 前 `const remembered = await api.get_remembered_path('upload-target-dir')`，`inputValue = remembered?.value || '/sdcard/Download'`
- `startsWith('/')` 校验通过后 `await api.set_remembered_path('upload-target-dir', targetDir)`（失败不阻塞上传流程）
- api 获取提前到函数开头（prompt 之前就要用）

**ImageModule.vue（图片发送目标目录，key `send-image-target-dir`）：**
- 同款改造：`sendImagesToDevices` 里 `targetDir` 默认值改为 `(await api.get_remembered_path('send-image-target-dir'))?.value || '/sdcard/AutoJS6/images'`
- 校验通过后 `await api.set_remembered_path('send-image-target-dir', targetDir)`

### 3. FileTransferAPI（PC 文件对话框起始目录）：JSON → 数据库

- `__init__(self, script_api, store=None)`：`store` 为 `DeviceStore | None`（None = 内存模式）
- 删除 `state_path` 参数与 JSON 读写逻辑（`_load_last_dir`/`_save_last_dir` 改用 store）
- `_load_last_dir`：`store.get_setting('file-pick-last-dir')`，目录失效视为空
- `_save_last_dir`：`store.set_setting('file-pick-last-dir', d)`
- main.py 组装：`FileTransferAPI(self._script, store=self._device._store)`（组装层访问私有 store 引用，与 DeviceAPI 共享同一连接）
- 键：`file-pick-last-dir`

### 4. pywebview.d.ts 类型

```ts
get_remembered_path: (key: string) => Promise<{ key: string; value: string | null }>
set_remembered_path: (key: string, path: string) => Promise<{ success: boolean }>
```

## 测试

### 后端

- `tests/test_root_api.py`：新增带临时 db_path 的 fixture（现有 root_api fixture 未传 db_path 是内存模式），测：
  - `set_remembered_path` → `get_remembered_path` 往返（真实 sqlite）
  - 参数透传断言
  - 内存模式（无 db）：get 返回 value=None，set 不抛异常
- `tests/test_file_api.py`：`api_pair` fixture 改用临时 `DeviceStore(db_path=tmp)` 传入 FileTransferAPI；`TestUploadFilesPathMemory` 的 5 个测试改为通过 store 预置/断言（`store.set_setting('file-pick-last-dir', ...)` 预置，断言 `store.get_setting(...)`）

### 前端

- `DeviceDetail.test.ts`：beforeEach 的 api mock 加 `get_remembered_path`（默认 resolve `{key, value: null}`）与 `set_remembered_path`（resolve `{success: true}`）；移除 `localStorage.clear()`；4 个 localStorage 测试改为：
  - get 返回 `/sdcard/AutoJS6` → prompt inputValue 用它
  - get 返回 null → 默认 `/sdcard/Download`
  - 确认目录后 `set_remembered_path` 被调用且参数正确
  - 非法目录不调用 `set_remembered_path`
- `ImageModule.test.ts`：同款改造（key `send-image-target-dir`）

## 不做的事（YAGNI）

- 不做 per-device 目标目录记忆（多设备各记各的）——单键全局即可
- 不做 import_images 等其他对话框的起始目录记忆
- 不改 pywebview `private_mode`（一行可修 localStorage，但既然统一走数据库，不依赖浏览器存储更稳；两个方案都不做）
- 不做设置表 UI（settings 表仅内部使用）
