"""单台 AutoJS 设备的 HTTP 连接管理器

封装 HTTP 通信、心跳检测、断线重连逻辑。所有状态操作线程安全。
截图等上层功能通过 exec_script 自行实现，不属于本模块职责。
"""

import json
import random
import socket
import threading
import time
import urllib.request
import urllib.error
from enum import Enum
from typing import Callable, Optional
from urllib.parse import quote


class ConnectionState(Enum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"


class DeviceConnection:
    """管理单台 AutoJS 设备的 HTTP 连接和生命周期"""

    def __init__(
        self,
        ip: str,
        port: int,
        timeout: float = 5.0,
        heartbeat_interval: float = 30.0,
        heartbeat_fail_threshold: int = 3,
        reconnect_base_delay: float = 1.0,
        reconnect_max_delay: float = 30.0,
        on_state_change: Optional[Callable[["DeviceConnection"], None]] = None,
    ):
        self.ip = ip
        # IPv6 字面地址在 URL 和 Host 头中需用方括号包裹
        self._url_host = f"[{ip}]" if ":" in ip else ip
        self.port = port
        self.timeout = timeout
        self.heartbeat_interval = heartbeat_interval
        self.heartbeat_fail_threshold = heartbeat_fail_threshold
        self.reconnect_base_delay = reconnect_base_delay
        self.reconnect_max_delay = reconnect_max_delay
        self._on_state_change = on_state_change

        self.state = ConnectionState.DISCONNECTED
        self._last_device_info: Optional[dict] = None
        self._reconnect_retry: int = 0
        self._reconnect_max: int = 10
        self._auto_reconnect: bool = True

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._heartbeat_thread: Optional[threading.Thread] = None
        self._reconnect_thread: Optional[threading.Thread] = None

    @property
    def base_url(self) -> str:
        return f"http://{self._url_host}:{self.port}"

    @property
    def reconnect_retry(self) -> int:
        with self._lock:
            return self._reconnect_retry

    @property
    def last_device_info(self) -> Optional[dict]:
        with self._lock:
            return dict(self._last_device_info) if self._last_device_info else None

    # ---- Public API ----

    def connect(self) -> dict:
        """GET /ping 验证连接，成功后启动心跳

        Returns:
            dict: 设备信息，含 latency 字段

        Raises:
            ConnectionError
        """
        with self._lock:
            if self.state == ConnectionState.CONNECTED:
                return dict(self._last_device_info) if self._last_device_info else {}
            self.state = ConnectionState.CONNECTING
            self._stop_event.clear()

        try:
            info = self.ping()
            device_info = info.get("device", {})
            device_info["latency"] = info.get("latency", 0)

            with self._lock:
                self.state = ConnectionState.CONNECTED
                self._last_device_info = device_info
                self._reconnect_retry = 0
                self._start_heartbeat()

            self._notify()
            return device_info
        except ConnectionError:
            with self._lock:
                self.state = ConnectionState.DISCONNECTED
            self._notify()
            raise

    def disconnect(self) -> None:
        """主动断开连接，停止心跳和重连线程"""
        with self._lock:
            was_connected = self.state in (ConnectionState.CONNECTED, ConnectionState.RECONNECTING)
            self.state = ConnectionState.DISCONNECTED
            self._stop_event.set()
        self._join_threads()
        if was_connected:
            self._notify()

    def ping(self) -> dict:
        """单次 GET /ping

        Returns:
            dict: {"status": "ok", "device": {...}, "latency": <ms>}

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/ping"
        start = time.monotonic()
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            data["latency"] = int((time.monotonic() - start) * 1000)
            return data
        except urllib.error.URLError as e:
            raise ConnectionError(f"连接 {self._url_host}:{self.port} 失败: {e.reason}") from e
        except Exception as e:
            raise ConnectionError(f"请求 {self._url_host}:{self.port} 失败: {e}") from e

    def exec_script(self, script: str, timeout: float = 10.0) -> dict:
        """POST /exec 执行 AutoJS 代码

        Args:
            script: 要执行的 JavaScript 代码字符串
            timeout: 超时秒数（exec 可能耗时较长）

        Returns:
            dict: {"status": "success", "result": "..."}
              或 {"status": "error", "message": "..."}

            返回值始终是字符串；脚本需自行将二进制数据转为 base64。

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/exec"
        body = json.dumps({"script": script}).encode("utf-8")
        try:
            req = urllib.request.Request(url, data=body, method="POST")
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = json.loads(e.read().decode("utf-8", errors="replace")).get("message", "")
            except Exception:
                pass
            msg = detail or f"HTTP {e.code}"
            raise ConnectionError(f"exec 失败: {msg}") from e
        except Exception as e:
            raise ConnectionError(f"exec 失败: {e}") from e

    def screenshot(self, timeout: float = 30.0) -> bytes:
        """GET /screenshot 获取设备截图，返回原始图片字节"""
        try:
            sock = socket.create_connection((self.ip, self.port), timeout=timeout)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024 * 1024)
            sock.settimeout(timeout)

            request = (
                f"GET /screenshot HTTP/1.1\r\n"
                f"Host: {self._url_host}:{self.port}\r\n"
                f"Connection: close\r\n"
                f"\r\n"
            )
            sock.sendall(request.encode("ascii"))

            chunks = []
            while True:
                chunk = sock.recv(65536)
                if not chunk:
                    break
                chunks.append(chunk)
            sock.close()

            data = b"".join(chunks)
            header_end = data.find(b"\r\n\r\n")
            if header_end == -1:
                raise ConnectionError("screenshot 失败: 无效的 HTTP 响应")
            return data[header_end + 4:]
        except socket.timeout:
            raise ConnectionError(f"screenshot 超时 ({timeout}s)")
        except Exception as e:
            raise ConnectionError(f"screenshot 失败: {e}") from e

    def find_image(self, template_base64: str, threshold: float = 0.7,
                   region: dict | None = None, timeout: float = 30.0,
                   scale: float = 1.0, scale_target: str = "template") -> dict:
        """POST /find-image 在设备屏幕上匹配模板图片

        Args:
            template_base64: 模板图片的 base64 编码
            threshold: 匹配阈值 (0~1)
            region: 可选搜索区域 {x, y, w, h}
            scale: 缩放比例 0.01~1.0（1.0 不缩放，只缩不放）
            scale_target: 缩放对象 "template"（模板图）/ "screen"（屏幕截图）
            timeout: 超时秒数

        Returns:
            dict: {"success": true, "matches": [...], "matchCount": N}

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/find-image"
        body_dict = {
            "image": template_base64, "threshold": threshold,
            "scale": scale, "scaleTarget": scale_target,
        }
        if region:
            body_dict["region"] = region
        body = json.dumps(body_dict).encode("utf-8")
        try:
            req = urllib.request.Request(url, data=body, method="POST")
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = json.loads(e.read().decode("utf-8", errors="replace")).get("error", "")
            except Exception:
                pass
            msg = detail or f"HTTP {e.code}"
            raise ConnectionError(f"find-image 失败: {msg}") from e
        except Exception as e:
            raise ConnectionError(f"find-image 失败: {e}") from e

    def ocr(self, region: dict | None = None, image_base64: str | None = None,
            timeout: float = 30.0) -> dict:
        """POST /ocr 识别文字（屏幕截图或指定图片）

        Args:
            region: 可选识别区域 {x, y, w, h}，不传则识别全屏/整图
            image_base64: 可选图片 base64，传则识别该图片，不传则截屏识别
            timeout: 超时秒数

        Returns:
            dict: {"success": true, "texts": [...], "error": null}

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/ocr"
        body_dict: dict = {}
        if region:
            body_dict["region"] = region
        if image_base64:
            body_dict["image"] = image_base64
        body = json.dumps(body_dict).encode("utf-8")
        try:
            req = urllib.request.Request(url, data=body, method="POST")
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = json.loads(e.read().decode("utf-8", errors="replace")).get("error", "")
            except Exception:
                pass
            msg = detail or f"HTTP {e.code}"
            raise ConnectionError(f"ocr 失败: {msg}") from e
        except Exception as e:
            raise ConnectionError(f"ocr 失败: {e}") from e

    def upload_file(self, target_dir: str, filename: str, data: bytes,
                    timeout: float = 60.0, overwrite: bool = False) -> dict:
        """POST /upload 上传图片到设备存储

        Args:
            target_dir: 设备端目标目录（绝对路径）
            filename: 目标文件名
            data: 图片原始字节
            timeout: 超时秒数（大图传输预留）
            overwrite: True 时覆盖同名文件，False 时设备端自动改名

        Returns:
            dict: {"success": True, "path": "..."}
                  或 {"success": False, "error": "..."}

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/upload?dir={quote(target_dir, safe='')}&name={quote(filename, safe='')}"
        if overwrite:
            url += "&overwrite=1"
        try:
            req = urllib.request.Request(url, data=data, method="POST")
            req.add_header("Content-Type", "application/octet-stream")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                resp_json = json.loads(e.read().decode("utf-8", errors="replace"))
                detail = resp_json.get("error") or resp_json.get("message", "")
            except Exception:
                pass
            msg = detail or f"HTTP {e.code}"
            raise ConnectionError(f"upload 失败: {msg}") from e
        except Exception as e:
            raise ConnectionError(f"upload 失败: {e}") from e

    def get_device_info(self) -> dict:
        """GET /info 获取扩展设备信息

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/info"
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            raise ConnectionError(f"info 失败: {e}") from e

    def set_reconnect_config(self, reconnect_max: int, auto_reconnect: bool) -> None:
        """同步 DeviceInfo 中的重连配置"""
        with self._lock:
            self._reconnect_max = reconnect_max
            self._auto_reconnect = auto_reconnect

    # ---- Internal ----

    def _notify(self) -> None:
        if self._on_state_change:
            try:
                self._on_state_change(self)
            except Exception:
                pass

    def _start_heartbeat(self) -> None:
        if self._heartbeat_thread and self._heartbeat_thread.is_alive():
            return
        self._stop_event.clear()
        self._heartbeat_thread = threading.Thread(
            target=self._heartbeat_loop, daemon=True,
            name=f"hb-{self.ip}:{self.port}"
        )
        self._heartbeat_thread.start()

    def _heartbeat_loop(self) -> None:
        fail_count = 0
        while not self._stop_event.wait(self.heartbeat_interval):
            try:
                info = self.ping()
                with self._lock:
                    self._last_device_info = info.get("device", {})
                    self._last_device_info["latency"] = info.get("latency", 0)
                fail_count = 0
            except ConnectionError:
                fail_count += 1
                if fail_count >= self.heartbeat_fail_threshold:
                    with self._lock:
                        if not self._auto_reconnect:
                            self.state = ConnectionState.DISCONNECTED
                            self._stop_event.set()
                            self._notify()
                            return
                        self.state = ConnectionState.RECONNECTING
                    self._notify()
                    self._start_reconnect()
                    return

    def _start_reconnect(self) -> None:
        if self._reconnect_thread and self._reconnect_thread.is_alive():
            return
        self._reconnect_thread = threading.Thread(
            target=self._reconnect_loop, daemon=True,
            name=f"rc-{self.ip}:{self.port}"
        )
        self._reconnect_thread.start()

    def _reconnect_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                attempt = self._reconnect_retry
                max_retries = self._reconnect_max
            if attempt >= max_retries:
                with self._lock:
                    self.state = ConnectionState.DISCONNECTED
                self._notify()
                return

            delay = self._calc_delay(attempt)
            if self._stop_event.wait(delay):
                return

            try:
                info = self.ping()
                device_info = info.get("device", {})
                device_info["latency"] = info.get("latency", 0)
                with self._lock:
                    self.state = ConnectionState.CONNECTED
                    self._last_device_info = device_info
                    self._reconnect_retry = 0
                self._notify()
                self._start_heartbeat()
                return
            except ConnectionError:
                with self._lock:
                    self._reconnect_retry += 1
                self._notify()

    def _calc_delay(self, attempt: int) -> float:
        exponential = self.reconnect_base_delay * (2 ** attempt)
        jitter = random.uniform(0, 0.5 * exponential)
        return min(exponential + jitter, self.reconnect_max_delay)

    def _join_threads(self) -> None:
        for t in (self._heartbeat_thread, self._reconnect_thread):
            if t and t.is_alive():
                t.join(timeout=2.0)
        self._heartbeat_thread = None
        self._reconnect_thread = None
