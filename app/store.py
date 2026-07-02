"""设备列表 SQLite 持久化存储"""
import json
import sqlite3
import sys
from app.api import DeviceInfo


class DeviceStore:
    """封装设备配置的 SQLite 读写，持久化失败不影响调用方"""

    def __init__(self, db_path: str):
        self._db_path = db_path
        self._healthy = True
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        try:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    id          TEXT PRIMARY KEY,
                    name        TEXT NOT NULL,
                    ip          TEXT NOT NULL,
                    port        INTEGER NOT NULL DEFAULT 9319,
                    status      TEXT NOT NULL DEFAULT 'offline',
                    selected    INTEGER NOT NULL DEFAULT 0,
                    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
                )
            """)
            # 向后兼容：为旧数据库添加 selected 列
            try:
                self._conn.execute("ALTER TABLE devices ADD COLUMN selected INTEGER NOT NULL DEFAULT 0")
            except sqlite3.OperationalError:
                pass  # 列已存在
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS settings (
                    key   TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
            """)
            self._conn.commit()
        except sqlite3.Error as e:
            print(f"[DeviceStore] 数据库初始化失败: {e}", file=sys.stderr)
            self._healthy = False

    def close(self):
        self._healthy = False
        self._conn.close()

    # ---- 读 ----

    def load_all(self) -> dict[str, DeviceInfo]:
        """从数据库加载所有设备，失败返回空字典"""
        if not self._healthy:
            return {}
        try:
            rows = self._conn.execute(
                "SELECT id, name, ip, port, status, selected FROM devices"
            ).fetchall()
        except sqlite3.Error as e:
            print(f"[DeviceStore] load_all 失败: {e}", file=sys.stderr)
            return {}

        result: dict[str, DeviceInfo] = {}
        for row in rows:
            dev_id, name, ip, port, status, selected = row
            result[dev_id] = DeviceInfo(
                id=dev_id, name=name, ip=ip, port=port, status=status,
                selected=bool(selected),
            )
        return result

    def get_online_ids(self) -> list[str]:
        """查询上次在线（status='online' 或 'reconnecting'）的设备 ID"""
        if not self._healthy:
            return []
        try:
            rows = self._conn.execute(
                "SELECT id FROM devices WHERE status IN ('online', 'reconnecting')"
            ).fetchall()
        except sqlite3.Error as e:
            print(f"[DeviceStore] get_online_ids 失败: {e}", file=sys.stderr)
            return []
        return [row[0] for row in rows]

    # ---- 写 ----

    def insert(self, device: DeviceInfo) -> None:
        """插入或替换设备记录"""
        if not self._healthy:
            return
        try:
            self._conn.execute(
                """INSERT INTO devices (id, name, ip, port, status, selected, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                   ON CONFLICT(id) DO UPDATE SET
                       name = excluded.name,
                       ip = excluded.ip,
                       port = excluded.port,
                       status = excluded.status,
                       selected = excluded.selected,
                       updated_at = excluded.updated_at""",
                (device.id, device.name, device.ip, device.port, device.status, int(device.selected)),
            )
            self._conn.commit()
        except sqlite3.Error as e:
            print(f"[DeviceStore] insert 失败: {e}", file=sys.stderr)

    def delete(self, device_id: str) -> None:
        """删除设备记录"""
        if not self._healthy:
            return
        try:
            self._conn.execute(
                "DELETE FROM devices WHERE id = ?", (device_id,)
            )
            self._conn.commit()
        except sqlite3.Error as e:
            print(f"[DeviceStore] delete 失败: {e}", file=sys.stderr)

    def update_status(self, device_id: str, status: str) -> None:
        """更新设备状态"""
        if not self._healthy:
            return
        try:
            self._conn.execute(
                "UPDATE devices SET status = ?, updated_at = datetime('now') WHERE id = ?",
                (status, device_id),
            )
            self._conn.commit()
        except sqlite3.Error as e:
            print(f"[DeviceStore] update_status 失败: {e}", file=sys.stderr)

    # ---- 通用设置 ----

    def set_setting(self, key: str, value: str) -> None:
        """写入或覆盖设置"""
        if not self._healthy:
            return
        try:
            self._conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
            self._conn.commit()
        except sqlite3.Error as e:
            print(f"[DeviceStore] set_setting({key}) 失败: {e}", file=sys.stderr)

    def get_setting(self, key: str) -> str | None:
        """读取设置，不存在或失败返回 None"""
        if not self._healthy:
            return None
        try:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE key = ?", (key,)
            ).fetchone()
            return row[0] if row else None
        except sqlite3.Error as e:
            print(f"[DeviceStore] get_setting({key}) 失败: {e}", file=sys.stderr)
            return None
