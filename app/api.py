"""暴露给前端 JS 的 Python 设备管理 API"""

import sys
import threading
import uuid
from dataclasses import dataclass
from typing import Optional

from app.connection import ConnectionState, DeviceConnection


@dataclass
class DeviceInfo:
    id: str
    name: str
    ip: str
    port: int
    status: str = "offline"
    latency: Optional[int] = None
    resolution: Optional[str] = None
    autojs_version: Optional[str] = None
    online_duration: Optional[int] = None
    reconnect_retry: int = 0
    reconnect_max: int = 10
    auto_reconnect: bool = True
    selected: bool = False

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "ip": self.ip,
            "port": self.port,
            "status": self.status,
            "latency": self.latency,
            "resolution": self.resolution,
            "autojsVersion": self.autojs_version,
            "onlineDuration": self.online_duration,
            "reconnectRetry": self.reconnect_retry,
            "reconnectMax": self.reconnect_max,
            "autoReconnect": self.auto_reconnect,
            "selected": self.selected,
        }


class DeviceAPI:
    """设备管理 API，通过 window.pywebview.api 暴露给前端"""

    def __init__(self, db_path: Optional[str] = None):
        self._devices: dict[str, DeviceInfo] = {}
        self._connections: dict[str, DeviceConnection] = {}
        self._lock = threading.RLock()
        self._store = None

        if db_path:
            try:
                from app.store import DeviceStore
                self._store = DeviceStore(db_path)
                self._devices = self._store.load_all()
            except Exception as e:
                print(f"[DeviceAPI] 持久化初始化失败，降级到内存模式: {e}", file=sys.stderr)

    # ---- CRUD ----

    def add_device(self, name: str, ip: str, port: int) -> dict:
        with self._lock:
            dev = DeviceInfo(
                id=f"dev_{uuid.uuid4().hex[:12]}",
                name=name, ip=ip, port=port,
            )
            self._devices[dev.id] = dev
            if self._store:
                self._store.insert(dev)
            return dev.to_dict()

    def remove_device(self, device_id: str) -> None:
        conn = None
        with self._lock:
            if device_id not in self._devices:
                return
            conn = self._connections.pop(device_id, None)
            del self._devices[device_id]
            if self._store:
                self._store.delete(device_id)
        if conn:
            conn.disconnect()

    def list_devices(self) -> list[dict]:
        with self._lock:
            return [d.to_dict() for d in self._devices.values()]

    def get_device(self, device_id: str) -> Optional[dict]:
        with self._lock:
            dev = self._devices.get(device_id)
            return dev.to_dict() if dev else None

    # ---- 连接管理 ----

    def connect_device(self, device_id: str) -> dict:
        """发起 HTTP 连接，同步阻塞直到成功或失败；HTTP 期间不持有锁"""
        with self._lock:
            dev = self._devices.get(device_id)
            if not dev:
                raise ValueError(f"设备不存在: {device_id}")

            conn = self._connections.get(device_id)
            if not conn:
                conn = DeviceConnection(
                    ip=dev.ip, port=dev.port,
                    timeout=5.0,
                    heartbeat_interval=30.0,
                    on_state_change=self._on_conn_state_change,
                )
                conn.set_reconnect_config(dev.reconnect_max, dev.auto_reconnect)
                self._connections[device_id] = conn

            dev.status = "reconnecting"

        try:
            info = conn.connect()
            with self._lock:
                dev.status = "online"
                dev.latency = info.get("latency")
                dev.resolution = info.get("resolution")
                dev.autojs_version = info.get("autojsVersion")
                dev.online_duration = info.get("uptime")
                dev.reconnect_retry = 0
            return dev.to_dict()
        except ConnectionError:
            with self._lock:
                dev.status = "offline"
                dev.latency = None
                self._connections.pop(device_id, None)
            raise

    def disconnect_device(self, device_id: str) -> dict:
        """主动断开连接"""
        conn = None
        with self._lock:
            dev = self._devices.get(device_id)
            conn = self._connections.pop(device_id, None)
            if dev:
                dev.status = "offline"
                dev.latency = None
                dev.online_duration = None
                if self._store:
                    self._store.update_status(device_id, "offline")
        if conn:
            conn.disconnect()
        return dev.to_dict() if dev else {}

    def close(self):
        """释放内部资源（如数据库连接）"""
        if self._store:
            self._store.close()
            self._store = None

    def get_online_ids(self) -> list[str]:
        """返回上次在线（status='online' 或 'reconnecting'）的设备 ID 列表"""
        if self._store:
            return self._store.get_online_ids()
        return []

    # ---- 勾选状态 ----

    def set_selected(self, device_id: str, selected: bool) -> dict:
        """设置设备的勾选状态并持久化"""
        with self._lock:
            dev = self._devices.get(device_id)
            if not dev:
                raise ValueError(f"设备不存在: {device_id}")
            dev.selected = selected
            if self._store:
                self._store.insert(dev)
            return dev.to_dict()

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

    def _auto_reconnect_online(self, online_ids: list[str]) -> None:
        """后台重连上次在线的设备"""
        for device_id in online_ids:
            try:
                self.connect_device(device_id)
            except ConnectionError:
                if self._store:
                    self._store.update_status(device_id, "offline")
            except Exception as e:
                print(f"[DeviceAPI] 自动重连异常 {device_id}: {e}", file=sys.stderr)
                with self._lock:
                    if device_id in self._devices:
                        self._devices[device_id].status = "offline"
                if self._store:
                    self._store.update_status(device_id, "offline")

    # ---- 内部回调 ----

    def _on_conn_state_change(self, conn: DeviceConnection) -> None:
        """心跳/重连线程回调，更新 DeviceInfo 状态"""
        with self._lock:
            device_id = None
            for did, c in self._connections.items():
                if c is conn:
                    device_id = did
                    break
            if not device_id:
                return

            dev = self._devices.get(device_id)
            if not dev:
                return

            if conn.state == ConnectionState.CONNECTED:
                dev.status = "online"
                dev.reconnect_retry = 0
                info = conn.last_device_info
                if info:
                    dev.latency = info.get("latency")
                    dev.resolution = info.get("resolution")
                    dev.autojs_version = info.get("autojsVersion")
                    dev.online_duration = info.get("uptime")
                if self._store:
                    self._store.update_status(device_id, "online")
            elif conn.state == ConnectionState.RECONNECTING:
                dev.status = "reconnecting"
                dev.reconnect_retry = conn.reconnect_retry
                if self._store:
                    self._store.update_status(device_id, "reconnecting")
            elif conn.state == ConnectionState.DISCONNECTED:
                dev.status = "offline"
                dev.latency = None
                dev.online_duration = None
                self._connections.pop(device_id, None)
                if self._store:
                    self._store.update_status(device_id, "offline")
