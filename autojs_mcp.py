"""AutoJS MCP 服务 — 让 AI 客户端通过 MCP 协议操作 Android 设备"""

from app.api import DeviceInfo
from app.connection import DeviceConnection
from app.image_api import ImageAPI
from app.store import DeviceStore


class DeviceManager:
    """管理设备查找和连接复用"""

    def __init__(self, db_path: str | None = None, image_dir: str | None = None):
        self._store = DeviceStore(db_path) if db_path else None
        self._image_api = ImageAPI(image_dir=image_dir)

        # 从数据库加载设备
        self._devices: dict[str, DeviceInfo] = {}
        self._name_to_id: dict[str, str] = {}
        if self._store:
            self._devices = self._store.load_all()
            self._name_to_id = {d.name: did for did, d in self._devices.items()}

        self._connections: dict[str, DeviceConnection] = {}

    def get_device_by_name(self, name: str) -> tuple[str, DeviceInfo]:
        """按名称查找设备，找不到时抛出 ValueError 附带可用列表"""
        dev_id = self._name_to_id.get(name)
        if not dev_id:
            available = list(self._name_to_id.keys())
            msg = f"未找到设备 '{name}'"
            if available:
                msg += f"，可用设备: {available}"
            raise ValueError(msg)
        return dev_id, self._devices[dev_id]

    def get_connection(self, dev_id: str, dev: DeviceInfo) -> DeviceConnection:
        """获取或创建设备连接"""
        if dev_id not in self._connections:
            conn = DeviceConnection(ip=dev.ip, port=dev.port, timeout=5.0)
            conn.connect()
            self._connections[dev_id] = conn
        return self._connections[dev_id]

    def list_devices(self) -> list[dict]:
        """返回设备列表，尝试 ping 检测在线状态"""
        results = []
        for dev_id, dev in self._devices.items():
            info = {
                "name": dev.name,
                "ip": dev.ip,
                "port": dev.port,
                "status": "offline",
            }
            # 尝试 ping 检测在线
            try:
                conn = DeviceConnection(ip=dev.ip, port=dev.port, timeout=3.0)
                ping_result = conn.ping()
                info["status"] = "online"
                device_info = ping_result.get("device", {})
                info["latency"] = ping_result.get("latency")
                info["resolution"] = device_info.get("resolution")
                info["autojs_version"] = device_info.get("autojsVersion")
            except ConnectionError:
                pass
            results.append(info)
        return results

    def get_image_dir(self) -> str:
        return self._image_api._image_dir
