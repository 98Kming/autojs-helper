"""ScriptAPI 脚本管理测试"""

import json
import os
import tempfile
import threading
import time as t

import pytest

from app.image_api import ImageAPI
from app.script_api import ScriptAPI


@pytest.fixture
def image_api():
    with tempfile.TemporaryDirectory() as d:
        yield ImageAPI(image_dir=d)


class TestScriptCRUD:
    """脚本文件 CRUD 测试"""

    @pytest.fixture
    def script_dir(self):
        with tempfile.TemporaryDirectory() as d:
            yield d

    @pytest.fixture
    def api(self, script_dir):
        return ScriptAPI(script_dir=script_dir)

    def test_list_empty(self, api):
        assert api.script_list() == []

    def test_save_and_list(self, api):
        api.script_save("test.js", "console.log('hello')")
        lst = api.script_list()
        names = [s["name"] for s in lst]
        assert "test.js" in names

    def test_save_and_read(self, api):
        api.script_save("test.js", "console.log('hello')")
        data = api.script_read("test.js")
        assert data["name"] == "test.js"
        assert data["content"] == "console.log('hello')"

    def test_read_nonexistent(self, api):
        with pytest.raises(FileNotFoundError):
            api.script_read("nonexistent.js")

    def test_delete(self, api):
        api.script_save("test.js", "content")
        api.script_delete("test.js")
        assert api.script_list() == []

    def test_delete_nonexistent(self, api):
        api.script_delete("nonexistent.js")  # 不应抛异常

    def test_rename(self, api):
        api.script_save("old.js", "content")
        api.script_rename("old.js", "new.js")
        names = [s["name"] for s in api.script_list()]
        assert "old.js" not in names
        assert "new.js" in names
        assert api.script_read("new.js")["content"] == "content"

    def test_rename_nonexistent(self, api):
        with pytest.raises(FileNotFoundError):
            api.script_rename("nonexistent.js", "new.js")

    def test_rename_to_existing(self, api):
        """重命名到已存在的文件应自动加 (n) 后缀"""
        api.script_save("a.js", "content a")
        api.script_save("b.js", "content b")
        api.script_rename("a.js", "b.js")
        names = [s["name"] for s in api.script_list()]
        assert "a.js" not in names
        assert "b(1).js" in names
        assert "b.js" in names

    def test_save_duplicate_name(self, api):
        """保存同名文件应自动加 (n) 后缀"""
        api.script_save("test.js", "first")
        api.script_save("test.js", "second")
        names = [s["name"] for s in api.script_list()]
        assert "test.js" in names
        assert "test(1).js" in names

    def test_save_path_traversal_prevention(self, api):
        """防止路径穿越攻击"""
        with pytest.raises(ValueError):
            api.script_save("../outside.js", "content")
        with pytest.raises(ValueError):
            api.script_read("../outside.js")
        with pytest.raises(ValueError):
            api.script_delete("../outside.js")

    def test_rename_path_traversal(self, api):
        """重命名时防止路径穿越"""
        api.script_save("safe.js", "content")
        with pytest.raises(ValueError):
            api.script_rename("safe.js", "../outside.js")

    def test_list_sorted_by_mtime_desc(self, api):
        api.script_save("old.js", "old")
        t.sleep(0.05)
        api.script_save("new.js", "new")
        lst = api.script_list()
        assert lst[0]["name"] == "new.js"

    def test_list_excludes_non_js_files(self, api):
        api.script_save("script.js", "content")
        # 直接创建非 .js 文件
        with open(os.path.join(api._script_dir, "readme.md"), "w") as f:
            f.write("# readme")
        lst = api.script_list()
        assert all(s["name"].endswith(".js") for s in lst)


class TestCodeExec:
    """代码执行测试，使用 mock HTTP server"""

    @pytest.fixture
    def script_dir(self):
        with tempfile.TemporaryDirectory() as d:
            yield d

    @pytest.fixture
    def api(self, script_dir):
        return ScriptAPI(script_dir=script_dir)

    def test_code_exec_device_not_found(self, api):
        with pytest.raises(ValueError, match="设备不在线或不存在"):
            api.code_exec("nonexistent", "code")

    def test_code_exec_success(self, api, mock_server):
        host, port, _ = mock_server
        api.add_device_connection("dev_1", host, port)
        result = api.code_exec("dev_1", "toast('hello')")
        assert result["result"] is not None
        assert result.get("error") is None

    def test_code_exec_multi(self, api, mock_server):
        host, port, _ = mock_server
        api.add_device_connection("dev_1", host, port)
        api.add_device_connection("dev_2", host, port)
        results = api.code_exec_multi(["dev_1", "dev_2"], "toast('hello')")
        assert len(results) == 2
        for r in results:
            assert r["device_id"] in ("dev_1", "dev_2")
            assert "elapsed_ms" in r

    def test_screenshot_device_not_found(self, api):
        with pytest.raises(ValueError, match="设备不在线或不存在"):
            api.screenshot("nonexistent")

    def test_screenshot_success(self, api, mock_server):
        host, port, _ = mock_server
        api.add_device_connection("dev_1", host, port)
        result = api.screenshot("dev_1")
        assert result["success"] is True
        assert isinstance(result["data"], bytes)
        assert len(result["data"]) > 0
        assert result["device_id"] == "dev_1"
        assert result["error"] is None

    def test_screenshot_multi(self, api, mock_server):
        host, port, _ = mock_server
        api.add_device_connection("dev_1", host, port)
        api.add_device_connection("dev_2", host, port)
        results = api.screenshot_multi(["dev_1", "dev_2"])
        assert len(results) == 2
        for r in results:
            assert r["success"] is True
            assert isinstance(r["data"], bytes)
            assert r["device_id"] in ("dev_1", "dev_2")

    def test_find_image_on_device(self, api, mock_server, image_api):
        host, port, _ = mock_server
        # 创建并保存一张小图片作为模板
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        save_result = image_api.save_image("template.png", b64)
        assert save_result["success"]

        api.add_device_connection("dev1", host, port)
        result = api.find_image_on_device("dev1", "template.png", threshold=0.8, image_api=image_api)
        assert result["success"]
        assert result["matchCount"] == 1
        assert result["matches"][0]["x"] == 100
        req = mock_server[2].RequestHandlerClass.find_log[-1]
        assert req["scale"] == 1.0
        assert req["scaleTarget"] == "template"

    def test_find_image_on_device_forwards_scale(self, api, mock_server, image_api):
        """scale/scale_target 应透传到设备端请求体"""
        host, port, _ = mock_server
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("template.png", b64)

        api.add_device_connection("dev1", host, port)
        result = api.find_image_on_device("dev1", "template.png", threshold=0.8,
                                          scale=0.5, scale_target="screen",
                                          image_api=image_api)
        assert result["success"]
        req = mock_server[2].RequestHandlerClass.find_log[-1]
        assert req["scale"] == 0.5
        assert req["scaleTarget"] == "screen"

    def test_ocr_on_device_device_not_found(self, api):
        with pytest.raises(ValueError, match="设备不在线或不存在"):
            api.ocr_on_device("nonexistent")

    def test_ocr_on_device_success(self, api, mock_server):
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        region = {"x": 1, "y": 2, "w": 3, "h": 4}
        result = api.ocr_on_device("dev1", region)
        assert result["device_id"] == "dev1"
        assert result["success"] is True
        assert result["texts"][0]["text"] == "识别文字"
        assert result["image_base64"] == "fake_b64"
        assert result["image_width"] == 1080
        assert result["image_height"] == 2400
        assert result["error"] is None

    def test_ocr_on_device_with_image(self, api, mock_server):
        """传 image_base64 时透传到设备端请求体 image 字段"""
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        region = {"x": 1, "y": 2, "w": 3, "h": 4}
        result = api.ocr_on_device("dev1", region, image_base64="fake_img")
        assert result["success"] is True

    def test_ocr_on_device_connection_error(self, api, mock_server):
        """连接错误时返回错误 dict 而非抛异常"""
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        # 指向一个未监听的端口制造连接失败
        api.add_device_connection("dev2", "127.0.0.1", 1)
        result = api.ocr_on_device("dev2", {"x": 0, "y": 0, "w": 1, "h": 1})
        assert result["success"] is False
        assert result["texts"] == []
        assert result["error"] is not None

    def test_send_image_to_device_success(self, api, mock_server, image_api):
        """成功发送：设备端收到原始图片字节与编码后的目录"""
        host, port, _ = mock_server
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("template.png", b64)

        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "template.png", "/sdcard/AutoJS6/images", image_api=image_api)
        assert result["success"] is True
        assert result["path"] == "/sdcard/AutoJS6/images/template.png"
        assert result["error"] is None
        path, body = mock_server[2].RequestHandlerClass.upload_log[-1]
        assert "dir=%2Fsdcard%2FAutoJS6%2Fimages" in path
        assert "name=template.png" in path
        assert body == minimal_png  # 与保存的图片字节一致

    def test_send_image_to_device_device_not_found(self, api):
        with pytest.raises(ValueError, match="设备不在线或不存在"):
            api.send_image_to_device("nonexistent", "a.png", "/sdcard/AutoJS6/images")

    def test_send_image_to_device_image_missing(self, api, mock_server, image_api):
        """图片不存在返回失败而非抛异常"""
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "missing.png", "/sdcard/AutoJS6/images", image_api=image_api)
        assert result["success"] is False
        assert result["error"] is not None

    def test_send_image_to_device_no_image_api(self, api, mock_server):
        """缺 image_api 返回明确错误"""
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images")
        assert result["success"] is False
        assert result["error"] == "缺少 image_api"

    def test_send_image_to_device_connection_error(self, api, mock_server, image_api):
        """连接失败返回错误 dict 而非抛异常（请求真正发出后才触发 ConnectionError）"""
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("a.png", b64)

        api.add_device_connection("dev2", "127.0.0.1", 1)
        result = api.send_image_to_device("dev2", "a.png", "/sdcard/AutoJS6/images", image_api=image_api)
        assert result["success"] is False
        assert result["error"] is not None
        # 必须真的走到连接层（区别于图片缺失分支的提前返回）
        assert "文件不存在" not in result["error"]
        assert result["path"] is None

    def test_send_image_to_device_device_error(self, api, mock_server, image_api):
        """设备端返回失败时透传 error，而非误报成功"""
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("fail.png", b64)

        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "fail.png", "/sdcard/AutoJS6/images", image_api=image_api)
        assert result["success"] is False
        assert result["error"] == "磁盘空间不足"
        assert result["path"] is None

    def test_send_image_to_device_name_encoded(self, api, mock_server, image_api):
        """含中文/空格的文件名应 URL 编码后透传到请求 URL"""
        host, port, _ = mock_server
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        from urllib.parse import quote
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("模板 图.png", b64)

        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "模板 图.png", "/sdcard/AutoJS6/images", image_api=image_api)
        assert result["success"] is True
        path, _ = mock_server[2].RequestHandlerClass.upload_log[-1]
        assert f"name={quote('模板 图.png', safe='')}" in path
        assert "%20" in path  # 空格确实被编码

    def test_send_image_to_device_overwrite_url_param(self, api, mock_server, image_api):
        """overwrite=True 时请求 URL 含 overwrite=1"""
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("template.png", b64)
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "template.png", "/sdcard/AutoJS6/images",
                                          image_api=image_api, overwrite=True)
        assert result["success"] is True
        path, _ = mock_server[2].RequestHandlerClass.upload_log[-1]
        assert "overwrite=1" in path

    def test_send_image_to_device_default_no_overwrite_param(self, api, mock_server, image_api):
        """默认（不覆盖）请求 URL 不含 overwrite 参数"""
        minimal_png = bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452"
            "00010000000108060000001f15c48900"
            "00000a49444154789c62600000000200"
            "0141f98bc20000000049454e44ae4260"
            "82"
        )
        import base64
        b64 = base64.b64encode(minimal_png).decode("ascii")
        image_api.save_image("template.png", b64)
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "template.png", "/sdcard/AutoJS6/images",
                                          image_api=image_api)
        assert result["success"] is True
        path, _ = mock_server[2].RequestHandlerClass.upload_log[-1]
        assert "overwrite" not in path


# --- Mock HTTP Server ---

@pytest.fixture
def mock_server():
    from http.server import HTTPServer, BaseHTTPRequestHandler

    class Handler(BaseHTTPRequestHandler):
        find_log: list = []  # 记录收到的 /find-image 请求体
        upload_log: list = []  # 记录收到的 (path, body_bytes)

        def do_GET(self):
            if self.path == "/ping":
                self._send_json(200, json.dumps({"status": "ok"}).encode())
            elif self.path == "/screenshot":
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
                self._send_json(200, json.dumps({"status": "success", "result": "exec_ok"}).encode())
            elif self.path == "/find-image":
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                req = json.loads(body)
                assert "image" in req
                type(self).find_log.append(req)
                data = json.dumps({
                    "success": True,
                    "matches": [{"x": 100, "y": 200, "similarity": 0.95}],
                    "matchCount": 1,
                }).encode()
                self._send_json(200, data)
            elif self.path == "/ocr":
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                req = json.loads(body)
                assert req.get("region") == {"x": 1, "y": 2, "w": 3, "h": 4}
                if "image" in req:
                    assert req["image"] == "fake_img"
                data = json.dumps({
                    "success": True,
                    "texts": [
                        {"text": "识别文字", "confidence": 0.9,
                         "bounds": {"left": 1, "top": 2, "right": 3, "bottom": 4}},
                    ],
                    "image_base64": "fake_b64",
                    "image_width": 1080,
                    "image_height": 2400,
                }).encode()
                self._send_json(200, data)
            elif self.path.startswith("/upload?"):
                from urllib.parse import parse_qs
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                type(self).upload_log.append((self.path, body))
                name = parse_qs(self.path.split("?", 1)[1]).get("name", [""])[0]
                if "fail" in name:
                    data = json.dumps({"success": False, "error": "磁盘空间不足"}).encode()
                else:
                    data = json.dumps({
                        "success": True,
                        "path": "/sdcard/AutoJS6/images/template.png",
                    }).encode()
                self._send_json(200, data)
            else:
                self.send_response(404)
                self.end_headers()

        def _send_json(self, status, data):
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield "127.0.0.1", server.server_port, server
    server.shutdown()


class TestGetConnection:
    """get_connection 公开方法测试（FileTransferAPI 依赖它拿连接）"""

    @pytest.fixture
    def script_dir(self):
        with tempfile.TemporaryDirectory() as d:
            yield d

    @pytest.fixture
    def api(self, script_dir):
        return ScriptAPI(script_dir=script_dir)

    def test_get_connection_registered(self, api):
        """注册连接后返回 DeviceConnection"""
        api.add_device_connection("dev1", "1.1.1.1", 9319)
        conn = api.get_connection("dev1")
        assert conn is not None
        assert conn.ip == "1.1.1.1"

    def test_get_connection_missing_returns_none(self, api):
        """未注册连接返回 None 而非抛异常"""
        assert api.get_connection("nope") is None

    def test_get_connection_after_remove(self, api):
        """移除连接后返回 None"""
        api.add_device_connection("dev1", "1.1.1.1", 9319)
        api.remove_device_connection("dev1")
        assert api.get_connection("dev1") is None
