"""暴露给前端 JS 的 Python 设备管理 API"""

from dataclasses import dataclass, field, asdict
from typing import Optional
import uuid


@dataclass
class DeviceInfo:
    id: str
    name: str
    ip: str
    port: int
    status: str = "offline"
    is_active: bool = False
    latency: Optional[int] = None
    resolution: Optional[str] = None
    autojs_version: Optional[str] = None
    online_duration: Optional[int] = None
    reconnect_retry: int = 0
    reconnect_max: int = 10
    auto_reconnect: bool = True

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "ip": self.ip,
            "port": self.port,
            "status": self.status,
            "isActive": self.is_active,
            "latency": self.latency,
            "resolution": self.resolution,
            "autojsVersion": self.autojs_version,
            "onlineDuration": self.online_duration,
            "reconnectRetry": self.reconnect_retry,
            "reconnectMax": self.reconnect_max,
            "autoReconnect": self.auto_reconnect,
        }


class DeviceAPI:
    """设备管理 API，通过 window.pywebview.api 暴露给前端"""

    def __init__(self):
        self._devices: dict[str, DeviceInfo] = {}
        self._active_device_id: Optional[str] = None

    def add_device(self, name: str, ip: str, port: int) -> dict:
        dev = DeviceInfo(
            id=f"dev_{uuid.uuid4().hex[:12]}",
            name=name, ip=ip, port=port,
        )
        if not self._devices:
            dev.is_active = True
            self._active_device_id = dev.id
        self._devices[dev.id] = dev
        return dev.to_dict()

    def remove_device(self, device_id: str) -> None:
        if device_id not in self._devices:
            return
        was_active = self._devices[device_id].is_active
        del self._devices[device_id]
        if was_active and self._devices:
            first = next(iter(self._devices.values()))
            first.is_active = True
            self._active_device_id = first.id

    def list_devices(self) -> list[dict]:
        return [d.to_dict() for d in self._devices.values()]

    def get_device(self, device_id: str) -> Optional[dict]:
        dev = self._devices.get(device_id)
        return dev.to_dict() if dev else None

    def set_active(self, device_id: str) -> None:
        for d in self._devices.values():
            d.is_active = (d.id == device_id)
        self._active_device_id = device_id

    def get_active_device(self) -> Optional[dict]:
        if self._active_device_id:
            return self.get_device(self._active_device_id)
        return None
