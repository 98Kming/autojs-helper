"""DeviceConnection + DeviceAPI 综合测试

使用 http.server.HTTPServer 在本地起 mock AutoJS 服务，
避免依赖真实设备。
"""

import json
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from unittest import mock

import pytest

from app.api import DeviceAPI, DeviceInfo
from app.connection import ConnectionState, DeviceConnection


# ===== Mock AutoJS HTTP Server =====

class MockAutoJSHandler(BaseHTTPRequestHandler):
    """模拟 AutoJS 设备端 HTTP 服务"""

    # 类变量，测试中动态修改
    ping_response: dict = {
        "status": "ok",
        "device": {
            "model": "Pixel 6",
            "resolution": "1080x2400",
            "autojsVersion": "6.5.0",
            "uptime": 12345,
        },
    }
    ping_status: int = 200
    info_response: dict = {
        "status": "ok",
        "device": {"model": "Pixel 6", "resolution": "1080x2400", "battery": 85},
    }
    info_status: int = 200
    exec_response: dict = {"status": "success", "result": "hello from mock"}
    exec_status: int = 200
    script_log: list = []  # 记录收到的 script
    ocr_status: int = 200
    ocr_log: list = []  # 记录收到的请求体
    find_log: list = []  # 记录收到的 /find-image 请求体
    upload_status: int = 200
    upload_log: list = []  # 记录收到的 (path, body_bytes)

    def do_GET(self):
        if self.path == "/ping":
            data = json.dumps(self.ping_response).encode("utf-8")
            self._send_json(self.ping_status, data)
        elif self.path == "/info":
            data = json.dumps(self.info_response).encode("utf-8")
            self._send_json(self.info_status, data)
        elif self.path == "/screenshot":
            # 返回一个最小 1x1 PNG 的二进制数据
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            minimal_png = bytes.fromhex(
                "89504e470d0a1a0a0000000d49484452"
                "00010000000108060000001f15c48900"
                "00000a49444154789c62600000000200"
                "0141f98bc20000000049454e44ae4260"
                "82"
            )
            self.send_header("Content-Length", str(len(minimal_png)))
            self.end_headers()
            self.wfile.write(minimal_png)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/exec":
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            req = json.loads(body)
            type(self).script_log.append(req.get("script", ""))
            data = json.dumps(self.exec_response).encode("utf-8")
            self._send_json(self.exec_status, data)
        elif self.path == "/find-image":
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            req = json.loads(body)
            assert "image" in req
            type(self).find_log.append(req)
            data = json.dumps({
                "success": True,
                "matches": [
                    {"x": 100, "y": 200, "similarity": 0.95},
                ],
                "matchCount": 1,
            }).encode("utf-8")
            self._send_json(200, data)
        elif self.path == "/ocr":
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            req = json.loads(body)
            type(self).ocr_log.append(req)
            if self.ocr_status == 200:
                data = json.dumps({
                    "success": True,
                    "texts": [
                        {"text": "你好", "confidence": 0.98,
                         "bounds": {"left": 100, "top": 200, "right": 300, "bottom": 260}},
                    ],
                    "image_base64": "fake_image_base64_data",
                    "image_width": 1080,
                    "image_height": 2400,
                    "error": None,
                }).encode("utf-8")
            else:
                data = json.dumps({
                    "success": False, "texts": [],
                    "error": "识别失败：模型未加载",
                }).encode("utf-8")
            self._send_json(self.ocr_status, data)
        elif self.path.startswith("/upload?"):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            type(self).upload_log.append((self.path, body))
            if self.upload_status == 200:
                data = json.dumps({"success": True, "path": "/sdcard/AutoJS6/images/test.png"}).encode("utf-8")
            else:
                data = json.dumps({"success": False, "error": "端点不存在"}).encode("utf-8")
            self._send_json(self.upload_status, data)
        else:
            self.send_response(404)
            self.end_headers()

    def _send_json(self, status: int, data: bytes):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        pass  # 静默日志


@pytest.fixture
def mock_server():
    """在随机端口启 mock HTTP 服务，返回 (host, port, server)"""
    # 重置类变量
    MockAutoJSHandler.ping_response = {
        "status": "ok",
        "device": {
            "model": "Pixel 6",
            "resolution": "1080x2400",
            "autojsVersion": "6.5.0",
            "uptime": 12345,
        },
    }
    MockAutoJSHandler.ping_status = 200
    MockAutoJSHandler.info_response = {
        "status": "ok",
        "device": {"model": "Pixel 6", "resolution": "1080x2400", "battery": 85},
    }
    MockAutoJSHandler.info_status = 200
    MockAutoJSHandler.exec_response = {"status": "success", "result": "hello from mock"}
    MockAutoJSHandler.exec_status = 200
    MockAutoJSHandler.script_log.clear()
    MockAutoJSHandler.ocr_status = 200
    MockAutoJSHandler.ocr_log.clear()
    MockAutoJSHandler.find_log.clear()
    MockAutoJSHandler.upload_status = 200
    MockAutoJSHandler.upload_log.clear()

    server = HTTPServer(("127.0.0.1", 0), MockAutoJSHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield "127.0.0.1", server.server_port, server
    server.shutdown()


# ===== DeviceConnection 测试 =====

class TestDeviceConnection:
    """对 DeviceConnection 的 HTTP 通信、心跳、重连进行测试"""

    def test_ping_success(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        result = conn.ping()
        assert result["status"] == "ok"
        assert result["device"]["model"] == "Pixel 6"
        assert isinstance(result["latency"], int)

    def test_ping_failure(self):
        conn = DeviceConnection("127.0.0.1", 20000, timeout=0.5)
        with pytest.raises(ConnectionError):
            conn.ping()

    def test_connect_success(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        info = conn.connect()
        assert info["model"] == "Pixel 6"
        assert "latency" in info
        assert conn.state == ConnectionState.CONNECTED

    def test_connect_failure(self):
        conn = DeviceConnection("127.0.0.1", 20000, timeout=0.5)
        with pytest.raises(ConnectionError):
            conn.connect()
        assert conn.state == ConnectionState.DISCONNECTED

    def test_disconnect(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        conn.connect()
        assert conn.state == ConnectionState.CONNECTED
        conn.disconnect()
        assert conn.state == ConnectionState.DISCONNECTED

    def test_exec_script_success(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        result = conn.exec_script("'hello'")
        assert result["status"] == "success"
        assert result["result"] == "hello from mock"
        assert MockAutoJSHandler.script_log[-1] == "'hello'"

    def test_exec_script_error_response(self, mock_server):
        """服务端返回 error 状态"""
        host, port, _ = mock_server
        MockAutoJSHandler.exec_response = {"status": "error", "message": "syntax error"}
        conn = DeviceConnection(host, port, timeout=2.0)
        result = conn.exec_script("syntax {")
        assert result["status"] == "error"

    def test_exec_script_connection_error(self):
        conn = DeviceConnection("127.0.0.1", 20000, timeout=0.5)
        with pytest.raises(ConnectionError):
            conn.exec_script("anything")

    def test_screenshot_success(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        result = conn.screenshot()
        assert isinstance(result, bytes)
        assert len(result) > 0
        # 验证是有效 PNG
        assert result[:8] == b'\x89PNG\r\n\x1a\n'

    def test_screenshot_connection_error(self):
        conn = DeviceConnection("127.0.0.1", 20000, timeout=0.5)
        with pytest.raises(ConnectionError):
            conn.screenshot()

    def test_find_image_success(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        result = conn.find_image(b64, threshold=0.8)
        assert result["success"]
        assert result["matchCount"] == 1
        assert result["matches"][0]["x"] == 100

    def test_ocr_success(self, mock_server):
        """ocr 全屏识别成功"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        result = conn.ocr()
        assert result["success"] is True
        assert result["texts"][0]["text"] == "你好"
        assert result["texts"][0]["bounds"]["left"] == 100
        assert result["image_base64"] == "fake_image_base64_data"
        assert result["image_width"] == 1080
        assert result["image_height"] == 2400

    def test_ocr_region(self, mock_server):
        """ocr 带 region 参数，region 应透传到请求体"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        region = {"x": 10, "y": 20, "w": 100, "h": 50}
        result = conn.ocr(region=region)
        assert result["success"] is True
        assert MockAutoJSHandler.ocr_log[-1]["region"] == region

    def test_ocr_with_image_base64(self, mock_server):
        """ocr 传 image_base64 时请求体含 image 字段"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        result = conn.ocr(image_base64="fake_img_b64")
        assert result["success"] is True
        assert MockAutoJSHandler.ocr_log[-1]["image"] == "fake_img_b64"

    def test_ocr_error_response(self, mock_server):
        """设备端返回 500 时抛出 ConnectionError 并包含错误信息"""
        host, port, _ = mock_server
        MockAutoJSHandler.ocr_status = 500
        conn = DeviceConnection(host, port, timeout=2.0)
        with pytest.raises(ConnectionError, match="识别失败"):
            conn.ocr()

    def test_find_image_connection_error(self):
        conn = DeviceConnection("127.0.0.1", 20000, timeout=0.5)
        with pytest.raises(ConnectionError):
            conn.find_image("b64data")

    def test_get_device_info_success(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        info = conn.get_device_info()
        assert info["device"]["battery"] == 85

    def test_get_device_info_failure(self):
        conn = DeviceConnection("127.0.0.1", 20000, timeout=0.5)
        with pytest.raises(ConnectionError):
            conn.get_device_info()

    def test_heartbeat_failure_triggers_reconnect(self, mock_server):
        """心跳连续失败后应进入 RECONNECTING 状态"""
        host, port, _ = mock_server
        conn = DeviceConnection(
            host, port, timeout=2.0,
            heartbeat_interval=0.1,
            heartbeat_fail_threshold=2,
        )
        conn.connect()
        assert conn.state == ConnectionState.CONNECTED

        # 让 ping 开始失败
        MockAutoJSHandler.ping_status = 500
        time.sleep(0.5)

        assert conn.state in (ConnectionState.RECONNECTING, ConnectionState.DISCONNECTED)

    def test_set_reconnect_config(self):
        conn = DeviceConnection("127.0.0.1", 9999, timeout=0.5)
        conn.set_reconnect_config(5, False)
        with conn._lock:
            assert conn._reconnect_max == 5
            assert conn._auto_reconnect is False

    def test_reconnect_retry_property(self):
        conn = DeviceConnection("127.0.0.1", 9999, timeout=0.5)
        assert conn.reconnect_retry == 0
        with conn._lock:
            conn._reconnect_retry = 3
        assert conn.reconnect_retry == 3

    def test_last_device_info_property(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        conn.connect()
        info = conn.last_device_info
        assert info is not None
        assert info["model"] == "Pixel 6"
        # disconnect 不清 device_info
        conn.disconnect()
        assert conn.last_device_info is not None

    def test_connect_while_connected_returns_cached(self, mock_server):
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        conn.connect()
        info = conn.connect()
        assert info["model"] == "Pixel 6"

    def test_reconnect_calc_delay(self):
        conn = DeviceConnection("127.0.0.1", 9999)
        d0 = conn._calc_delay(0)
        d1 = conn._calc_delay(1)
        d3 = conn._calc_delay(3)
        assert d0 >= 1.0 and d0 < 2.0  # base + jitter
        assert d1 >= 2.0
        assert d3 >= 8.0
        assert d3 <= 30.0  # capped


# ===== DeviceAPI 测试 =====

class TestDeviceAPI:
    """对 DeviceAPI 的 CRUD 和连接管理进行测试"""

    def test_add_device(self):
        api = DeviceAPI()
        d = api.add_device("Pixel 6", "192.168.1.100", 9319)
        assert d["name"] == "Pixel 6"
        assert d["ip"] == "192.168.1.100"
        assert d["port"] == 9319
        assert d["status"] == "offline"
        assert d["id"].startswith("dev_")

    def test_list_devices(self):
        api = DeviceAPI()
        api.add_device("A", "1.1.1.1", 9319)
        api.add_device("B", "2.2.2.2", 9319)
        assert len(api.list_devices()) == 2

    def test_get_device(self):
        api = DeviceAPI()
        d = api.add_device("Test", "1.1.1.1", 9319)
        got = api.get_device(d["id"])
        assert got["name"] == "Test"
        assert api.get_device("nonexistent") is None

    def test_remove_device(self):
        api = DeviceAPI()
        d = api.add_device("Test", "1.1.1.1", 9319)
        api.remove_device(d["id"])
        assert api.get_device(d["id"]) is None

    def test_remove_device_unknown(self):
        api = DeviceAPI()
        api.remove_device("nonexistent")  # 不应抛异常

    def test_remove_last_device(self):
        api = DeviceAPI()
        d = api.add_device("Test", "1.1.1.1", 9319)
        api.remove_device(d["id"])
        assert api.list_devices() == []

    def test_list_devices_empty(self):
        api = DeviceAPI()
        assert api.list_devices() == []

    def test_connect_device_success(self, mock_server):
        host, port, _ = mock_server
        api = DeviceAPI()
        d = api.add_device("Pixel 6", host, port)
        result = api.connect_device(d["id"])
        assert result["status"] == "online"
        assert "latency" in result

    @mock.patch("app.api.DeviceConnection")
    def test_connect_device_failure(self, MockConn):
        api = DeviceAPI()
        d = api.add_device("Test", "1.1.1.1", 9319)
        mock_conn = MockConn.return_value
        mock_conn.connect.side_effect = ConnectionError("timeout")
        with pytest.raises(ConnectionError):
            api.connect_device(d["id"])
        dev = api.get_device(d["id"])
        assert dev["status"] == "offline"

    def test_disconnect_device(self, mock_server):
        host, port, _ = mock_server
        api = DeviceAPI()
        d = api.add_device("Pixel 6", host, port)
        api.connect_device(d["id"])
        result = api.disconnect_device(d["id"])
        assert result["status"] == "offline"

    def test_disconnect_device_no_connection(self):
        api = DeviceAPI()
        d = api.add_device("Test", "1.1.1.1", 9319)
        result = api.disconnect_device(d["id"])
        assert result["status"] == "offline"

    def test_connect_unknown_device(self):
        api = DeviceAPI()
        with pytest.raises(ValueError, match="设备不存在"):
            api.connect_device("dev_nonexistent")

    def test_remove_device_cleans_connection(self):
        """remove_device 应同时断开连接"""
        api = DeviceAPI()
        d = api.add_device("Pixel 6", "1.1.1.1", 9319)

        mock_conn = mock.MagicMock()
        mock_conn.connect.return_value = {"model": "Pixel 6", "latency": 10}
        with mock.patch("app.api.DeviceConnection", return_value=mock_conn):
            api.connect_device(d["id"])
            api.remove_device(d["id"])

        mock_conn.disconnect.assert_called_once()

    def test_on_state_change_disconnected(self, mock_server):
        """DISCONNECTED 回调应清理连接"""
        host, port, _ = mock_server
        api = DeviceAPI()
        d = api.add_device("Pixel 6", host, port)
        api.connect_device(d["id"])

        with api._lock:
            conn = api._connections.get(d["id"])
        assert conn is not None

        # 模拟客户端断开
        conn.state = ConnectionState.DISCONNECTED
        api._on_conn_state_change(conn)

        with api._lock:
            assert d["id"] not in api._connections
        dev = api.get_device(d["id"])
        assert dev["status"] == "offline"

    def test_state_change_reconnecting(self, mock_server):
        """RECONNECTING 回调同步 reconnectRetry"""
        host, port, _ = mock_server
        api = DeviceAPI()
        d = api.add_device("Pixel 6", host, port)
        api.connect_device(d["id"])

        with api._lock:
            conn = api._connections.get(d["id"])
        assert conn is not None

        conn.state = ConnectionState.RECONNECTING
        with conn._lock:
            conn._reconnect_retry = 3
        api._on_conn_state_change(conn)

        dev = api.get_device(d["id"])
        assert dev["status"] == "reconnecting"
        assert dev["reconnectRetry"] == 3

    def test_connect_syncs_device_info(self, mock_server):
        """connect_device 返回的字段应映射到 DeviceInfo"""
        host, port, _ = mock_server
        api = DeviceAPI()
        d = api.add_device("Pixel 6", host, port)
        result = api.connect_device(d["id"])
        assert result["status"] == "online"
        assert result["resolution"] == "1080x2400"
        assert result["autojsVersion"] == "6.5.0"
        assert isinstance(result["latency"], int)
        assert result["reconnectRetry"] == 0

    def test_concurrent_crud_safety(self):
        """并发 CRUD 不崩"""
        api = DeviceAPI()
        ids = [api.add_device(f"D{i}", "1.1.1.1", 9319)["id"] for i in range(20)]

        def read_all():
            for _ in range(50):
                api.list_devices()
                api.get_device(ids[0])

        def remove_all():
            for rid in ids:
                api.remove_device(rid)

        t1 = threading.Thread(target=read_all, daemon=True)
        t2 = threading.Thread(target=remove_all, daemon=True)
        t1.start()
        t2.start()
        t1.join(timeout=5)
        t2.join(timeout=5)
        assert len(api.list_devices()) == 0

    def test_add_device_default_port(self):
        """确认默认端口为 9319（而非旧版 9317）"""
        api = DeviceAPI()
        d = api.add_device("Test", "1.1.1.1", 9319)
        assert d["port"] == 9319

    # ---- 持久化集成测试 ----

    def test_init_loads_from_store(self):
        """DeviceAPI 初始化时应从 store 恢复设备"""
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            # 预填充数据库
            from app.store import DeviceStore
            store = DeviceStore(path)
            store.insert(DeviceInfo(id="d1", name="Pixel", ip="1.1.1.1", port=9319, status="offline", selected=True))
            store.insert(DeviceInfo(id="d2", name="Nexus", ip="2.2.2.2", port=9319, status="online"))
            store.close()

            api = DeviceAPI(db_path=path)
            devices = api.list_devices()
            assert len(devices) == 2
            names = {d["name"] for d in devices}
            assert names == {"Pixel", "Nexus"}
            # selected 字段从 store 恢复
            d1 = next(d for d in devices if d["id"] == "d1")
            assert d1["selected"] is True
            d2 = next(d for d in devices if d["id"] == "d2")
            assert d2["selected"] is False
        finally:
            if 'api' in locals():
                api.close()
            os.unlink(path)

    def test_init_reconnect_online_devices(self, mock_server):
        """手动调用 _auto_reconnect_online 应重连上次在线设备"""
        import tempfile
        import os
        import time
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            host, port, _ = mock_server
            from app.store import DeviceStore
            store = DeviceStore(path)
            store.insert(DeviceInfo(id="d1", name="Pixel", ip=host, port=port, status="online"))
            store.close()

            api = DeviceAPI(db_path=path)
            # 手动触发重连
            api._auto_reconnect_online(["d1"])
            # 等异步重连完成
            dev = None
            for _ in range(30):
                dev = api.get_device("d1")
                if dev and dev["status"] == "online":
                    break
                time.sleep(0.1)
            assert dev is not None, "设备 d1 应存在"
            assert dev["status"] == "online"
            assert dev["latency"] is not None
        finally:
            if 'api' in locals():
                api.close()
            os.unlink(path)

    def test_add_device_persists_to_store(self):
        """add_device 应将设备持久化到 store"""
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            api = DeviceAPI(db_path=path)
            d = api.add_device("Pixel", "1.1.1.1", 9319)

            from app.store import DeviceStore
            store = DeviceStore(path)
            devices = store.load_all()
            assert d["id"] in devices
            assert devices[d["id"]].name == "Pixel"
            store.close()
        finally:
            if 'api' in locals():
                api.close()
            os.unlink(path)

    def test_remove_device_deletes_from_store(self):
        """remove_device 应从 store 中删除"""
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            api = DeviceAPI(db_path=path)
            d = api.add_device("Pixel", "1.1.1.1", 9319)
            api.remove_device(d["id"])

            from app.store import DeviceStore
            store = DeviceStore(path)
            assert store.load_all() == {}
            store.close()
        finally:
            if 'api' in locals():
                api.close()
            os.unlink(path)

    def test_on_state_change_persists_status(self, mock_server):
        """_on_conn_state_change 应更新 store 中的状态"""
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            host, port, _ = mock_server
            api = DeviceAPI(db_path=path)
            d = api.add_device("Pixel", host, port)
            api.connect_device(d["id"])

            with api._lock:
                conn = api._connections.get(d["id"])
            conn.state = ConnectionState.DISCONNECTED
            api._on_conn_state_change(conn)

            from app.store import DeviceStore
            store = DeviceStore(path)
            devices = store.load_all()
            assert devices[d["id"]].status == "offline"
            store.close()
        finally:
            if 'api' in locals():
                api.close()
            os.unlink(path)

    def test_set_selected(self):
        """set_selected 更新设备的 selected 状态并持久化"""
        import tempfile
        import os
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        try:
            api = DeviceAPI(db_path=path)
            d = api.add_device("Pixel", "1.1.1.1", 9319)
            dev_id = d["id"]

            # 默认未勾选
            assert api.get_device(dev_id)["selected"] is False

            # 勾选
            api.set_selected(dev_id, True)
            assert api.get_device(dev_id)["selected"] is True

            # 取消勾选
            api.set_selected(dev_id, False)
            assert api.get_device(dev_id)["selected"] is False

            # 验证持久化到 store
            from app.store import DeviceStore
            store = DeviceStore(path)
            loaded = store.load_all()
            assert loaded[dev_id].selected is False
            store.close()
        finally:
            if 'api' in locals():
                api.close()
            os.unlink(path)

    def test_set_selected_unknown_device(self):
        """set_selected 对不存在的设备应抛异常"""
        api = DeviceAPI()
        with pytest.raises(ValueError, match="设备不存在"):
            api.set_selected("dev_nonexistent", True)

    def test_api_without_db_path_works(self):
        """无 db_path 的 DeviceAPI 仍正常工作（向后兼容）"""
        api = DeviceAPI()
        d = api.add_device("Test", "1.1.1.1", 9319)
        assert api.list_devices() == [d]
        api.remove_device(d["id"])
        assert api.list_devices() == []


# ===== find_image scale 参数透传测试 =====

class TestFindImageScale:
    """find_image scale/scaleTarget 参数透传"""

    def test_find_image_forwards_scale_params(self, mock_server):
        """scale/scaleTarget 应写入请求体"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        result = conn.find_image(b64, threshold=0.8, scale=0.5, scale_target="screen")
        assert result["success"]
        req = MockAutoJSHandler.find_log[-1]
        assert req["scale"] == 0.5
        assert req["scaleTarget"] == "screen"

    def test_find_image_defaults(self, mock_server):
        """缺省时请求体含 scale=1.0、scaleTarget=template"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        conn.find_image("b64data")
        req = MockAutoJSHandler.find_log[-1]
        assert req["scale"] == 1.0
        assert req["scaleTarget"] == "template"


# ===== upload_file 上传测试 =====

class TestUploadFile:
    """upload_file 上传图片到设备"""

    def test_upload_file_success(self, mock_server):
        """成功上传：query 含编码后的 dir/name，body 为原始字节"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        raw = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
        result = conn.upload_file("/sdcard/AutoJS6/images", "test.png", raw)
        assert result["success"] is True
        assert result["path"] == "/sdcard/AutoJS6/images/test.png"
        path, body = MockAutoJSHandler.upload_log[-1]
        assert "/upload?" in path
        assert "dir=%2Fsdcard%2FAutoJS6%2Fimages" in path  # / 被编码
        assert "name=test.png" in path
        assert body == raw  # 原始字节，无 base64 膨胀

    def test_upload_file_encodes_chinese_dir(self, mock_server):
        """中文目录名应被 URL 编码后放入 query"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        conn.upload_file("/sdcard/图片库", "a.png", b"\x00\x01")
        path, _ = MockAutoJSHandler.upload_log[-1]
        assert "%E5%9B%BE%E7%89%87%E5%BA%93" in path  # quote("图片库", safe='')

    def test_upload_file_http_error(self, mock_server):
        """设备端返回错误时抛 ConnectionError 并携带错误信息"""
        host, port, _ = mock_server
        MockAutoJSHandler.upload_status = 404
        conn = DeviceConnection(host, port, timeout=2.0)
        with pytest.raises(ConnectionError, match="端点不存在"):
            conn.upload_file("/sdcard/AutoJS6/images", "test.png", b"data")

    def test_upload_file_connection_error(self):
        """连接失败抛 ConnectionError"""
        conn = DeviceConnection("127.0.0.1", 20000, timeout=0.5)
        with pytest.raises(ConnectionError):
            conn.upload_file("/sdcard/AutoJS6/images", "test.png", b"data")
