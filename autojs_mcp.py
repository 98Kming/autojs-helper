"""AutoJS MCP 服务 — 让 AI 客户端通过 MCP 协议操作 Android 设备"""

from app.api import DeviceInfo
from app.connection import DeviceConnection
from app.image_api import ImageAPI
from app.store import DeviceStore
from datetime import datetime
from pathlib import Path
from mcp.server import MCPServer

import base64
import os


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


# ---- MCP Server ----

# 全局 DeviceManager 实例
_manager: DeviceManager | None = None


def get_manager() -> DeviceManager:
    global _manager
    if _manager is None:
        db_dir = Path.home() / ".autojs-helper"
        db_path = str(db_dir / "devices.db") if db_dir.exists() else None
        image_dir = str(db_dir / "images") if db_dir.exists() else None
        _manager = DeviceManager(db_path=db_path, image_dir=image_dir)
    return _manager


server = MCPServer("autojs-helper")


@server.tool(description="列出所有已注册设备及其在线状态")
def list_devices() -> list[dict]:
    """列出所有已注册设备及其在线状态"""
    return get_manager().list_devices()


@server.tool(description="在指定设备上执行 JavaScript 代码")
def exec_code(device_name: str, code: str, timeout: int = 10) -> dict:
    """在指定设备上执行 JavaScript 代码

    Args:
        device_name: 设备名称
        code: 要执行的 JS 代码
        timeout: 超时秒数（默认 10）
    """
    mgr = get_manager()
    try:
        dev_id, dev = mgr.get_device_by_name(device_name)
        conn = mgr.get_connection(dev_id, dev)
        resp = conn.exec_script(code, timeout=float(timeout))
        return {
            "success": resp.get("status") == "success",
            "output": resp.get("result", ""),
            "error": resp.get("message") if resp.get("status") == "error" else None,
        }
    except ValueError as e:
        return {"success": False, "output": "", "error": str(e)}
    except ConnectionError as e:
        return {"success": False, "output": "", "error": str(e)}


@server.tool(description="截取指定设备的屏幕并保存到图片库")
def screenshot(device_name: str) -> dict:
    """截取指定设备的屏幕并保存到图片库

    Args:
        device_name: 设备名称
    """
    mgr = get_manager()
    try:
        dev_id, dev = mgr.get_device_by_name(device_name)
        conn = mgr.get_connection(dev_id, dev)
        raw_bytes = conn.screenshot()

        # 保存到图片库
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{dev.name}_{ts}.jpg"
        b64_data = base64.b64encode(raw_bytes).decode("ascii")
        save_result = mgr._image_api.save_image(filename, b64_data)

        if not save_result["success"]:
            return {"success": False, "image_path": "", "width": 0, "height": 0, "error": save_result.get("reason")}

        saved_name = save_result["id"]
        full_path = os.path.join(mgr.get_image_dir(), saved_name)

        # 获取图片尺寸
        w, h = ImageAPI._get_image_dimensions(full_path)

        return {
            "success": True,
            "image_path": full_path,
            "width": w,
            "height": h,
        }
    except ValueError as e:
        return {"success": False, "image_path": "", "width": 0, "height": 0, "error": str(e)}
    except ConnectionError as e:
        return {"success": False, "image_path": "", "width": 0, "height": 0, "error": str(e)}


@server.tool(description="在设备屏幕上匹配模板图片")
def find_image(device_name: str, template_path: str, threshold: float = 0.8) -> dict:
    """在设备屏幕上匹配模板图片

    Args:
        device_name: 设备名称
        template_path: 模板图片本地文件路径
        threshold: 相似度阈值 0~1（默认 0.8）
    """
    mgr = get_manager()
    try:
        dev_id, dev = mgr.get_device_by_name(device_name)

        # 检查模板文件
        if not os.path.isfile(template_path):
            return {"found": False, "x": 0, "y": 0, "similarity": 0.0,
                    "error": f"模板图片不存在: {template_path}"}

        with open(template_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")

        conn = mgr.get_connection(dev_id, dev)
        resp = conn.find_image(b64, threshold=threshold)
        matches = resp.get("matches", [])

        if matches:
            best = matches[0]
            return {
                "found": True,
                "x": best.get("x", 0),
                "y": best.get("y", 0),
                "similarity": best.get("similarity", 0.0),
                "match_count": len(matches),
            }
        return {"found": False, "x": 0, "y": 0, "similarity": 0.0, "match_count": 0}
    except ValueError as e:
        return {"found": False, "x": 0, "y": 0, "similarity": 0.0, "error": str(e)}
    except ConnectionError as e:
        return {"found": False, "x": 0, "y": 0, "similarity": 0.0, "error": str(e)}


@server.tool(description="识别设备屏幕上的文字，可指定识别区域")
def ocr(device_name: str, region: dict | None = None) -> dict:
    """识别设备屏幕上的文字

    Args:
        device_name: 设备名称
        region: 可选识别区域 {x, y, w, h}，不传则识别全屏
    """
    mgr = get_manager()
    try:
        dev_id, dev = mgr.get_device_by_name(device_name)
        conn = mgr.get_connection(dev_id, dev)
        resp = conn.ocr(region=region, timeout=30.0)
        return {
            "success": resp.get("success", False),
            "texts": resp.get("texts", []),
            "image_base64": resp.get("image_base64"),
            "image_width": resp.get("image_width"),
            "image_height": resp.get("image_height"),
            "error": resp.get("error"),
        }
    except ValueError as e:
        return {"success": False, "texts": [], "image_base64": None,
                "image_width": None, "image_height": None, "error": str(e)}
    except ConnectionError as e:
        return {"success": False, "texts": [], "image_base64": None,
                "image_width": None, "image_height": None, "error": str(e)}


# ---- 入口 ----
if __name__ == "__main__":
    server.run(transport="stdio")
