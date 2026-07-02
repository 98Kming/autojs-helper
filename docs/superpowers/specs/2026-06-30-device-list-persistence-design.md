# 设备列表持久化设计

## 背景

设备列表当前完全存在于内存中（Python dict + Vue ref），应用关闭后所有设备数据丢失。用户每次重启都需要重新手动添加设备。

## 目标

- 重启后设备列表自动恢复，无需重新添加
- 启动时自动重连上次在线的设备
- 持久化失败不影响正常使用（降级到内存模式）
- 设备的勾选状态（selected）随设备一起持久化，重启后保留

## 技术方案

### 存储方式

SQLite 单文件，文件路径 `~/.autojs-helper/devices.db`，使用 Python 内置 `sqlite3` 模块，零外部依赖。

### 数据库表结构

```sql
CREATE TABLE IF NOT EXISTS devices (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    ip          TEXT NOT NULL,
    port        INTEGER NOT NULL DEFAULT 9319,
    status      TEXT NOT NULL DEFAULT 'offline',
    selected    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
```

持久化字段：配置（name, ip, port）、状态（status）、勾选（selected）。运行时字段（latency、resolution、autojsVersion 等）不存，每次连接时重新获取。

`settings` 表用于存储通用键值对设置，未来可扩展。

### 架构

```
main.py
  └── 计算 db_path = ~/.autojs-helper/devices.db
      └── 确保目录存在
          └── DeviceAPI(db_path)
                ├── DeviceStore(db_path)    ← app/store.py
                │     ├── load_all()
                │     ├── insert()          ← UPSERT，含 selected
                │     ├── delete()
                │     ├── update_status()
                │     ├── get_online_ids()
                │     ├── get_setting()
                │     └── set_setting()
                └── set_selected()          ← 暴露给前端的 API
```

### DeviceStore 接口 (`app/store.py` — 新建)

| 方法 | 说明 |
|------|------|
| `__init__(db_path)` | 打开数据库连接，执行建表。含向后兼容：为旧表 ADD COLUMN selected |
| `load_all()` → `dict[str, DeviceInfo]` | 加载所有设备，selected 转为 bool |
| `insert(device)` | UPSERT 写入设备（含 selected 字段） |
| `delete(device_id)` | 删除设备记录 |
| `update_status(device_id, status)` | 更新状态和 updated_at |
| `get_online_ids()` → `list[str]` | 查询上次在线的设备 ID |
| `get_setting(key)` → `str \| None` | 读取通用设置 |
| `set_setting(key, value)` | 写入通用设置 |

### DeviceAPI 集成 (`app/api.py` — 修改)

**初始化变更：**
- 构造时创建 `DeviceStore` 实例
- 调用 `load_all()` 从数据库恢复设备到内存字典
- 遍历 `get_online_ids()`，对每个发起 `connect_device()` 自动重连

**写入点嵌入：**
- `add_device()` → 追加 `self._store.insert(device)`
- `remove_device()` → 追加 `self._store.delete(device_id)`
- `_on_conn_state_change()` → 追加 `self._store.update_status(device_id, status)`

**新增 API：**
- `set_selected(device_id, selected)` → 修改内存中的 selected 状态，调用 `self._store.insert(dev)` 持久化（复用 insert 的 UPSERT 逻辑，不单独写 update_selected）

### main.py 变更

- 计算数据库路径 `Path.home() / '.autojs-helper' / 'devices.db'`
- `makedirs(parents=True, exist_ok=True)` 确保目录存在
- `DeviceAPI(db_path=...)` 传入路径
- 清理 main.py 中重复的自动重连代码（已移至 DeviceAPI）

### 错误处理

| 场景 | 处理 |
|------|------|
| 数据库不存在（首次启动） | 自动创建，load 返回空 |
| 数据库目录不存在 | main.py 启动时 mkdir |
| SQLite 读写失败 | log 到 stderr，内存操作继续，不中断 |
| 启动自动重连失败 | 状态回退为 offline，写入 DB，不阻塞启动 |
| 数据库文件损坏 | load 返回空，用户正常使用（覆盖写入） |

核心原则：**持久化是增强，不是依赖。**

### 前端

**勾选状态重构：**
- `DeviceInfo` 接口新增 `selected: boolean` 字段
- `selectedIds` 从独立的 `Set<string>` 改为 `computed`，从 devices 列表的 selected 字段推导，消除双数据源
- `toggleSelect()` 切换设备本地 selected 状态，异步调用 `api.set_selected()` 同步到后端
- 删除旧的 localStorage 持久化勾选 ID 的独立逻辑

**初始加载：**
- `loadDevices()` 新增 `selected` 字段的反序列化映射

**API 类型声明：**
- `pywebview.d.ts` 新增 `set_selected(device_id, selected)` 声明

## 文件变更清单

| 文件 | 操作 | 预计行数 |
|------|------|----------|
| `app/store.py` | 新建 | ~160 行 |
| `app/api.py` | 修改 | +30 行 |
| `main.py` | 修改 | +8 行 |
| `frontend/src/composables/useDevices.ts` | 修改 | +30 行 |
| `frontend/src/types/device.ts` | 修改 | +1 行 |
| `frontend/src/pywebview.d.ts` | 修改 | +3 行 |
| `tests/test_api.py` | 修改 | +60 行 |
| `tests/test_store.py` | 新建 | +30 行 |

## 验证

1. `pytest tests/ -v` 确认测试通过
2. 手动验证：启动 → 添加设备 → 勾选 → 关闭 → 重启 → 确认设备保留 + 勾选状态保留 + 在线设备自动重连
