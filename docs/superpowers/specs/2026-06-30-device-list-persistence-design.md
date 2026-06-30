# 设备列表持久化设计

## 背景

设备列表当前完全存在于内存中（Python dict + Vue ref），应用关闭后所有设备数据丢失。用户每次重启都需要重新手动添加设备。

## 目标

- 重启后设备列表自动恢复，无需重新添加
- 启动时自动重连上次在线的设备
- 持久化失败不影响正常使用（降级到内存模式）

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
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
```

只持久化配置（name, ip, port）和状态（status）。运行时字段（latency、resolution、autojsVersion 等）不存，每次连接时重新获取。

### 架构

```
main.py
  └── 计算 db_path = ~/.autojs-helper/devices.db
      └── 确保目录存在
          └── DeviceAPI(db_path)
                └── DeviceStore(db_path)    ← 新建 app/store.py
                      ├── load_all()
                      ├── insert()
                      ├── delete()
                      ├── update_status()
                      └── get_online_ids()
```

### DeviceStore 接口 (`app/store.py` — 新建)

| 方法 | 说明 |
|------|------|
| `__init__(db_path)` | 打开数据库连接，执行建表 |
| `load_all()` → `dict[str, DeviceInfo]` | 加载所有设备 |
| `insert(device)` | 插入设备记录 |
| `delete(device_id)` | 删除设备记录 |
| `update_status(device_id, status)` | 更新状态和 updated_at |
| `get_online_ids()` → `list[str]` | 查询上次在线的设备 ID |

### DeviceAPI 集成 (`app/api.py` — 修改)

**初始化变更：**
- 构造时创建 `DeviceStore` 实例
- 调用 `load_all()` 从数据库恢复设备到内存字典
- 遍历 `get_online_ids()`，对每个发起 `connect_device()` 自动重连

**写入点嵌入：**
- `add_device()` → 追加 `self._store.insert(device)`
- `remove_device()` → 追加 `self._store.delete(device_id)`
- `_on_conn_state_change()` → 追加 `self._store.update_status(device_id, status)`

### main.py 变更

- 计算数据库路径 `Path.home() / '.autojs-helper' / 'devices.db'`
- `makedirs(parents=True, exist_ok=True)` 确保目录存在
- `DeviceAPI(db_path=...)` 传入路径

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

零改动。持久化完全在 Python 层完成，对前端透明。

## 文件变更清单

| 文件 | 操作 | 预计行数 |
|------|------|----------|
| `app/store.py` | 新建 | ~80 行 |
| `app/api.py` | 修改 | +20 行 |
| `main.py` | 修改 | +8 行 |
| `tests/test_api.py` | 修改 | +60 行 |

## 验证

1. `pytest tests/ -v` 确认测试通过
2. 手动验证：启动 → 添加设备 → 关闭 → 重启 → 确认设备保留 + 在线设备自动重连
