"""MCP 服务测试"""

import os
import tempfile
from unittest.mock import patch, MagicMock

import pytest

from autojs_mcp import DeviceManager, list_devices, exec_code, screenshot, find_image, ocr
from app.api import DeviceInfo


@pytest.fixture
def device_manager():
    """创建带 mock 数据库的 DeviceManager"""
    with tempfile.TemporaryDirectory() as d:
        db_path = os.path.join(d, "test.db")
        image_dir = os.path.join(d, "images")
        os.makedirs(image_dir)

        mgr = DeviceManager(db_path=db_path, image_dir=image_dir)

        # 手动添加测试设备（绕过 store）
        dev = DeviceInfo(id="dev_test", name="test-device", ip="192.168.1.100", port=9319)
        mgr._devices[dev.id] = dev
        mgr._name_to_id[dev.name] = dev.id

        # 添加离线设备
        offline_dev = DeviceInfo(id="dev_offline", name="offline-device", ip="192.168.1.200", port=9319)
        mgr._devices[offline_dev.id] = offline_dev
        mgr._name_to_id[offline_dev.name] = offline_dev.id

        yield mgr

        # 关闭 SQLite 连接以允许 Windows 删除临时文件
        if mgr._store:
            mgr._store.close()


class TestDeviceManager:
    """DeviceManager 单元测试"""

    def test_get_device_by_name_found(self, device_manager):
        """按名称查找已注册设备"""
        dev_id, dev = device_manager.get_device_by_name("test-device")
        assert dev_id == "dev_test"
        assert dev.name == "test-device"
        assert dev.ip == "192.168.1.100"

    def test_get_device_by_name_not_found(self, device_manager):
        """按名称查找不存在的设备"""
        with pytest.raises(ValueError) as exc:
            device_manager.get_device_by_name("nonexistent")
        assert "未找到设备" in str(exc.value)
        assert "test-device" in str(exc.value)  # 应包含可用设备列表

    def test_list_devices_structure(self, device_manager):
        """list_devices 返回设备列表，每个元素包含 name/ip/port/status"""
        # list_devices 会尝试 ping，连接失败则标记 offline
        devices = device_manager.list_devices()
        assert len(devices) == 2
        for d in devices:
            assert "name" in d
            assert "ip" in d
            assert "port" in d
            assert "status" in d
            assert d["status"] == "offline"  # 无真实设备，应都离线


class TestMCPTools:
    """MCP tool 函数测试（mock 网络层）"""

    @patch("autojs_mcp.get_manager")
    def test_list_devices_tool(self, mock_get_mgr):
        """list_devices tool 返回设备列表"""
        mock_mgr = MagicMock()
        mock_mgr.list_devices.return_value = [
            {"name": "dev1", "ip": "1.1.1.1", "port": 9319, "status": "online"},
        ]
        mock_get_mgr.return_value = mock_mgr

        result = list_devices()
        assert len(result) == 1
        assert result[0]["name"] == "dev1"
        assert result[0]["status"] == "online"

    @patch("autojs_mcp.get_manager")
    def test_exec_code_success(self, mock_get_mgr):
        """exec_code 成功执行"""
        mock_mgr = MagicMock()
        mock_conn = MagicMock()
        mock_conn.exec_script.return_value = {"status": "success", "result": "hello"}
        mock_mgr.get_device_by_name.return_value = ("dev1", MagicMock())
        mock_mgr.get_connection.return_value = mock_conn
        mock_get_mgr.return_value = mock_mgr

        result = exec_code("test-device", "console.log('hello')")
        assert result["success"] is True
        assert result["output"] == "hello"
        assert result["error"] is None

    @patch("autojs_mcp.get_manager")
    def test_exec_code_device_not_found(self, mock_get_mgr):
        """exec_code 设备不存在应返回错误"""
        mock_mgr = MagicMock()
        mock_mgr.get_device_by_name.side_effect = ValueError("未找到设备 'bad'")
        mock_get_mgr.return_value = mock_mgr

        result = exec_code("bad", "code")
        assert result["success"] is False
        assert "未找到设备" in result["error"]

    @patch("autojs_mcp.get_manager")
    def test_exec_code_connection_error(self, mock_get_mgr):
        """exec_code 连接失败应返回错误信息"""
        mock_mgr = MagicMock()
        mock_conn = MagicMock()
        mock_conn.exec_script.side_effect = ConnectionError("设备离线")
        mock_mgr.get_device_by_name.return_value = ("dev1", MagicMock())
        mock_mgr.get_connection.return_value = mock_conn
        mock_get_mgr.return_value = mock_mgr

        result = exec_code("test-device", "code")
        assert result["success"] is False
        assert "设备离线" in result["error"]

    @patch("autojs_mcp.ImageAPI._get_image_dimensions")
    @patch("autojs_mcp.get_manager")
    def test_screenshot_success(self, mock_get_mgr, mock_get_dims):
        """screenshot 成功截图并保存"""
        mock_get_dims.return_value = (1920, 1080)
        mock_mgr = MagicMock()
        mock_conn = MagicMock()
        mock_conn.screenshot.return_value = b"fake_image_bytes"

        mock_dev = MagicMock()
        mock_dev.name = "test-device"
        mock_mgr.get_device_by_name.return_value = ("dev1", mock_dev)
        mock_mgr.get_connection.return_value = mock_conn
        mock_mgr._image_api.save_image.return_value = {"success": True, "id": "test.jpg"}
        mock_mgr.get_image_dir.return_value = "/tmp"
        mock_get_mgr.return_value = mock_mgr

        result = screenshot("test-device")
        assert result["success"] is True
        assert result["image_path"].endswith("test.jpg")
        assert result["width"] == 1920
        assert result["height"] == 1080

    @patch("autojs_mcp.get_manager")
    def test_find_image_success(self, mock_get_mgr):
        """find_image 成功匹配"""
        mock_mgr = MagicMock()
        mock_conn = MagicMock()
        mock_conn.find_image.return_value = {
            "success": True,
            "matches": [{"x": 100, "y": 200, "similarity": 0.95}],
            "matchCount": 1,
        }
        mock_mgr.get_device_by_name.return_value = ("dev1", MagicMock())
        mock_mgr.get_connection.return_value = mock_conn
        mock_get_mgr.return_value = mock_mgr

        # 创建临时模板图片
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            template_path = f.name
            f.write(b"fake_png")

        try:
            result = find_image("test-device", template_path)
            assert result["found"] is True
            assert result["x"] == 100
            assert result["y"] == 200
            assert result["similarity"] == 0.95
        finally:
            os.unlink(template_path)

    @patch("autojs_mcp.get_manager")
    def test_find_image_template_not_found(self, mock_get_mgr):
        """find_image 模板文件不存在"""
        mock_mgr = MagicMock()
        mock_mgr.get_device_by_name.return_value = ("dev1", MagicMock())
        mock_get_mgr.return_value = mock_mgr

        result = find_image("test-device", "/nonexistent/path.png")
        assert result["found"] is False
        assert "不存在" in result["error"]

    @patch("autojs_mcp.get_manager")
    def test_ocr_tool_success(self, mock_get_mgr):
        """ocr tool 全屏识别成功"""
        mock_mgr = MagicMock()
        mock_conn = MagicMock()
        mock_conn.ocr.return_value = {
            "success": True,
            "texts": [{"text": "你好", "confidence": 0.98,
                       "bounds": {"left": 100, "top": 200, "right": 300, "bottom": 260}}],
            "image_base64": "fake_b64",
            "image_width": 1080,
            "image_height": 2400,
            "error": None,
        }
        mock_mgr.get_device_by_name.return_value = ("dev1", MagicMock())
        mock_mgr.get_connection.return_value = mock_conn
        mock_get_mgr.return_value = mock_mgr

        result = ocr("test-device")
        assert result["success"] is True
        assert result["texts"][0]["text"] == "你好"
        assert result["texts"][0]["bounds"]["left"] == 100
        assert result["image_base64"] == "fake_b64"
        assert result["image_width"] == 1080
        assert result["image_height"] == 2400
        mock_conn.ocr.assert_called_once_with(region=None, timeout=30.0)

    @patch("autojs_mcp.get_manager")
    def test_ocr_tool_with_region(self, mock_get_mgr):
        """ocr tool 带 region 调用"""
        mock_mgr = MagicMock()
        mock_conn = MagicMock()
        mock_conn.ocr.return_value = {"success": True, "texts": [], "error": None}
        mock_mgr.get_device_by_name.return_value = ("dev1", MagicMock())
        mock_mgr.get_connection.return_value = mock_conn
        mock_get_mgr.return_value = mock_mgr

        region = {"x": 1, "y": 2, "w": 3, "h": 4}
        result = ocr("test-device", region=region)
        assert result["success"] is True
        mock_conn.ocr.assert_called_once_with(region=region, timeout=30.0)

    @patch("autojs_mcp.get_manager")
    def test_ocr_tool_device_not_found(self, mock_get_mgr):
        """ocr tool 设备不存在应返回错误"""
        mock_mgr = MagicMock()
        mock_mgr.get_device_by_name.side_effect = ValueError("未找到设备 'bad'")
        mock_get_mgr.return_value = mock_mgr

        result = ocr("bad")
        assert result["success"] is False
        assert result["texts"] == []
        assert "未找到设备" in result["error"]

    @patch("autojs_mcp.get_manager")
    def test_ocr_tool_connection_error(self, mock_get_mgr):
        """ocr tool 连接失败应返回错误信息"""
        mock_mgr = MagicMock()
        mock_conn = MagicMock()
        mock_conn.ocr.side_effect = ConnectionError("ocr 失败: 设备离线")
        mock_mgr.get_device_by_name.return_value = ("dev1", MagicMock())
        mock_mgr.get_connection.return_value = mock_conn
        mock_get_mgr.return_value = mock_mgr

        result = ocr("test-device")
        assert result["success"] is False
        assert result["texts"] == []
        assert "设备离线" in result["error"]
