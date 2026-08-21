"""_RootAPI 转发层测试

按 CLAUDE.md 规则，测试 API 必须从调用入口层（_RootAPI/main.py）打进去，
不能跳过转发层直接测实现层（ScriptAPI）。转发层是参数透传和异常处理最容易遗漏的地方。
"""

import os
import tempfile
from unittest import mock

import cv2
import numpy as np
import pytest

from main import _RootAPI


@pytest.fixture
def root_api():
    with tempfile.TemporaryDirectory() as d:
        with tempfile.TemporaryDirectory() as img_d:
            api = _RootAPI(script_dir=d, image_dir=img_d)
            yield api


@pytest.fixture
def image_dir(root_api):
    """从 _RootAPI 中获取 image_dir"""
    return root_api._image._image_dir


class TestRootAPIScriptOverwrite:
    """script_save overwrite 参数透传测试"""

    def test_save_new_file_with_overwrite(self, root_api):
        """overwrite=True 创建新文件"""
        result = root_api.script_save("test.js", "content", overwrite=True)
        assert result["name"] == "test.js"
        data = root_api.script_read("test.js")
        assert data["content"] == "content"

    def test_overwrite_existing_file(self, root_api):
        """overwrite=True 覆盖同名文件，不应产生 (1) 后缀"""
        root_api.script_save("test.js", "first", overwrite=True)
        result = root_api.script_save("test.js", "second", overwrite=True)
        assert result["name"] == "test.js"
        data = root_api.script_read("test.js")
        assert data["content"] == "second"

    def test_default_no_overwrite_preserved(self, root_api):
        """overwrite=False（默认）保存同名文件仍自动加后缀"""
        root_api.script_save("test.js", "first", overwrite=False)
        result = root_api.script_save("test.js", "second", overwrite=False)
        assert result["name"] == "test(1).js"
        data = root_api.script_read("test.js")
        assert data["content"] == "first"

    def test_overwrite_param_forwarded_through_root_api(self, root_api):
        """验证 overwrite 参数经过 _RootAPI 正确透传到 ScriptAPI

        这是转发层最容易遗漏的地方——参数名或位置不一致会导致静默失败。
        """
        root_api.script_save("a.js", "original", overwrite=True)
        root_api.script_save("b.js", "original", overwrite=False)

        result_a = root_api.script_save("a.js", "overwritten", overwrite=True)
        result_b = root_api.script_save("b.js", "suffixed", overwrite=False)

        assert result_a["name"] == "a.js"
        assert result_b["name"] == "b(1).js"


class TestRootAPIScriptReadNotFound:
    """_RootAPI.script_read 对不存在的文件处理"""

    def test_read_nonexistent_returns_none(self, root_api):
        """不存在的文件返回 {name, content: None} 而非抛异常"""
        result = root_api.script_read("nonexistent.js")
        assert result["name"] == "nonexistent.js"
        assert result["content"] is None

    def test_read_nonexistent_no_ext(self, root_api):
        """不存在的文件（无 .js 扩展名）返回原始 name 和 None"""
        result = root_api.script_read("missing")
        assert result["name"] == "missing"
        assert result["content"] is None


class TestRootAPIImageRename:
    """rename_image 转发层 + 功能测试"""

    def test_rename_success(self, root_api, image_dir):
        """正常重命名"""
        # 先创建一张测试图片
        src = os.path.join(image_dir, "old.png")
        with open(src, "wb") as f:
            f.write(b"dummy")
        result = root_api.rename_image("old.png", "new.png")
        assert result["success"]
        assert result["old_name"] == "old.png"
        assert result["new_name"] == "new.png"
        assert os.path.isfile(os.path.join(image_dir, "new.png"))
        assert not os.path.isfile(src)
        # 确认文件内容不变
        content = open(os.path.join(image_dir, "new.png"), "rb").read()
        assert content == b"dummy"

    def test_rename_file_not_found(self, root_api):
        """文件不存在返回错误"""
        result = root_api.rename_image("nonexistent.png", "new.png")
        assert not result["success"]
        assert "不存在" in result["reason"]

    def test_rename_extension_mismatch(self, root_api, image_dir):
        """扩展名不匹配返回错误"""
        src = os.path.join(image_dir, "test.png")
        with open(src, "wb") as f:
            f.write(b"dummy")
        result = root_api.rename_image("test.png", "test.jpg")
        assert not result["success"]
        assert "扩展名" in result["reason"]
        assert os.path.isfile(src)  # 原文件不变

    def test_rename_target_exists(self, root_api, image_dir):
        """目标文件名已存在返回错误"""
        for name in ["a.png", "b.png"]:
            with open(os.path.join(image_dir, name), "wb") as f:
                f.write(b"dummy")
        result = root_api.rename_image("a.png", "b.png")
        assert not result["success"]
        assert "已存在" in result["reason"]

    def test_rename_illegal_name(self, root_api, image_dir):
        """非法文件名返回错误"""
        src = os.path.join(image_dir, "safe.png")
        with open(src, "wb") as f:
            f.write(b"dummy")
        result = root_api.rename_image("safe.png", "../evil.png")
        assert not result["success"]
        assert "非法" in result["reason"]

    def test_rename_old_name_path_traversal(self, root_api, image_dir):
        """old_name 路径穿越返回错误"""
        src = os.path.join(image_dir, "safe.png")
        with open(src, "wb") as f:
            f.write(b"dummy")
        result = root_api.rename_image("../safe.png", "renamed.png")
        assert not result["success"]
        assert "非法" in result["reason"]


class TestRootAPIOCR:
    """ocr_on_device 转发层测试"""

    def test_ocr_on_device_forwards_region(self, root_api):
        """region 参数应原样透传到 ScriptAPI.ocr_on_device"""
        root_api._script.ocr_on_device = mock.Mock(return_value={
            "device_id": "dev1", "success": True,
            "texts": [{"text": "你好", "confidence": None, "bounds": None}],
            "error": None,
        })
        region = {"x": 1, "y": 2, "w": 3, "h": 4}
        result = root_api.ocr_on_device("dev1", region)
        assert result["success"] is True
        root_api._script.ocr_on_device.assert_called_once_with("dev1", region, None)

    def test_ocr_on_device_forwards_none_region(self, root_api):
        """region 缺省时应透传 None"""
        root_api._script.ocr_on_device = mock.Mock(return_value={
            "device_id": "dev1", "success": False, "texts": [], "error": "x",
        })
        root_api.ocr_on_device("dev1")
        root_api._script.ocr_on_device.assert_called_once_with("dev1", None, None)

    def test_ocr_on_device_forwards_image(self, root_api):
        """image_base64 参数应原样透传到 ScriptAPI.ocr_on_device"""
        root_api._script.ocr_on_device = mock.Mock(return_value={
            "device_id": "dev1", "success": True, "texts": [], "error": None,
        })
        root_api.ocr_on_device("dev1", None, "fake_img_b64")
        root_api._script.ocr_on_device.assert_called_once_with("dev1", None, "fake_img_b64")


class TestRootAPIFindImage:
    """find_image_on_device 转发层测试"""

    def test_find_image_on_device_forwards_scale(self, root_api):
        """scale/scale_target 应透传到 ScriptAPI.find_image_on_device

        转发层最容易遗漏参数——签名或调用处不一致会导致静默失败。
        """
        root_api._script.find_image_on_device = mock.Mock(return_value={
            "device_id": "dev1", "success": True, "matches": [], "matchCount": 0,
            "error": None,
        })
        region = {"x": 1, "y": 2, "w": 3, "h": 4}
        result = root_api.find_image_on_device("dev1", "template.png", threshold=0.8,
                                               region=region, scale=0.5, scale_target="screen")
        assert result["success"] is True
        root_api._script.find_image_on_device.assert_called_once_with(
            "dev1", "template.png", threshold=0.8, region=region,
            scale=0.5, scale_target="screen", image_api=mock.ANY)

    def test_find_image_on_device_defaults(self, root_api):
        """缺省时透传默认值"""
        root_api._script.find_image_on_device = mock.Mock(return_value={
            "device_id": "dev1", "success": False, "matches": [], "matchCount": 0,
            "error": "x",
        })
        root_api.find_image_on_device("dev1", "template.png")
        root_api._script.find_image_on_device.assert_called_once_with(
            "dev1", "template.png", threshold=0.7, region=None,
            scale=1.0, scale_target="template", image_api=mock.ANY)


class TestInRangeImage:
    """in_range_image 二值化（颜色范围过滤，对应 autox.js images.inRange）"""

    @pytest.fixture
    def red_img(self, image_dir):
        """创建一张 10x10 纯红图片（BGR=(0,0,255)）"""
        img = np.zeros((10, 10, 3), dtype=np.uint8)
        img[:, :] = (0, 0, 255)
        path = os.path.join(image_dir, "red.png")
        cv2.imwrite(path, img)
        return "red.png"

    def _read_result(self, root_api, result):
        """读取结果图（二值图，灰度模式）"""
        dst = os.path.join(root_api._image._image_dir, result["filename"])
        return cv2.imread(dst, cv2.IMREAD_GRAYSCALE)

    def test_full_range_all_white(self, root_api, red_img):
        """全范围 #000000~#ffffff → 全部变白"""
        result = root_api.in_range_image(red_img, "#000000", "#ffffff")
        assert result["success"]
        assert "_binary" in result["filename"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_exact_red_range_white(self, root_api, red_img):
        """范围恰好等于纯红 → 全部变白"""
        result = root_api.in_range_image(red_img, "#ff0000", "#ff0000")
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_wrong_color_range_black(self, root_api, red_img):
        """范围不含红色（纯绿）→ 全部变黑"""
        result = root_api.in_range_image(red_img, "#00ff00", "#00ff00")
        assert result["success"]
        assert (self._read_result(root_api, result) == 0).all()

    def test_upper_below_lower(self, root_api, red_img):
        """上界 < 下界 → 明确报错"""
        result = root_api.in_range_image(red_img, "#ffffff", "#000000")
        assert not result["success"]
        assert "下界" in result["reason"]

    def test_invalid_color(self, root_api, red_img):
        """无效颜色格式 → 明确报错"""
        result = root_api.in_range_image(red_img, "abc", "#ffffff")
        assert not result["success"]
        assert "无效的颜色值" in result["reason"]

    def test_uppercase_hex_equivalent(self, root_api, red_img):
        """大小写混写 hex 与标准写法等价"""
        result = root_api.in_range_image(red_img, "#FF0000", "#FF0000")
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_custom_filename(self, root_api, red_img):
        """自定义 filename 透传"""
        result = root_api.in_range_image(red_img, "#000000", "#ffffff", filename="custom_binary.png")
        assert result["success"]
        assert result["filename"] == "custom_binary.png"


class TestIntervalImage:
    """interval_image 色差二值化（对应 autox.js images.interval）"""

    @pytest.fixture
    def red_img(self, image_dir):
        """纯红图片（BGR=(0,0,255)，hex #ff0000）"""
        img = np.zeros((10, 10, 3), dtype=np.uint8)
        img[:, :] = (0, 0, 255)
        path = os.path.join(image_dir, "red.png")
        cv2.imwrite(path, img)
        return "red.png"

    @pytest.fixture
    def black_img(self, image_dir):
        """纯黑图片（hex #000000）"""
        img = np.zeros((10, 10, 3), dtype=np.uint8)
        path = os.path.join(image_dir, "black.png")
        cv2.imwrite(path, img)
        return "black.png"

    def _read_result(self, root_api, result):
        dst = os.path.join(root_api._image._image_dir, result["filename"])
        return cv2.imread(dst, cv2.IMREAD_GRAYSCALE)

    def test_exact_color_white(self, root_api, red_img):
        """容差 0 精确匹配中心色 → 全白"""
        result = root_api.interval_image(red_img, "#ff0000", 0)
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_color_mismatch_black(self, root_api, red_img):
        """容差 0 时中心色不匹配（#ff0100 vs #ff0000）→ 全黑"""
        result = root_api.interval_image(red_img, "#ff0100", 0)
        assert result["success"]
        assert (self._read_result(root_api, result) == 0).all()

    def test_interval_covers_color(self, root_api, red_img):
        """容差 16 覆盖纯红（#ff0000 ∈ [#e00000, #ff1010]）→ 全白"""
        result = root_api.interval_image(red_img, "#ff0000", 16)
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_clamp_lower_boundary(self, root_api, black_img):
        """#000000 ± 16 下界 clamp 到 0，纯黑像素在范围内 → 全白"""
        result = root_api.interval_image(black_img, "#000000", 16)
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_invalid_color(self, root_api, red_img):
        """无效颜色 → 明确报错"""
        result = root_api.interval_image(red_img, "abc", 16)
        assert not result["success"]
        assert "无效的颜色值" in result["reason"]

    def test_invalid_interval(self, root_api, red_img):
        """容差越界（-1、256）→ 明确报错"""
        for bad in (-1, 256):
            result = root_api.interval_image(red_img, "#ff0000", bad)
            assert not result["success"]
            assert "无效的容差值" in result["reason"]

    def test_default_filename(self, root_api, red_img):
        """默认文件名含 _interval"""
        result = root_api.interval_image(red_img, "#ff0000", 16)
        assert result["success"]
        assert "_interval" in result["filename"]

    def test_custom_filename(self, root_api, red_img):
        """自定义 filename 透传"""
        result = root_api.interval_image(red_img, "#ff0000", 16, filename="custom_interval.png")
        assert result["success"]
        assert result["filename"] == "custom_interval.png"


class TestRootAPISendImage:
    """send_image_to_device 转发层测试(入口层回归重点)"""

    def test_send_image_to_device_forwards(self, root_api):
        """device_id/img_id/target_dir 透传,image_api 注入 self._image"""
        root_api._script.send_image_to_device = mock.Mock(return_value={
            "device_id": "dev1", "success": True,
            "path": "/sdcard/AutoJS6/images/a.png", "error": None,
        })
        result = root_api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images")
        assert result["success"] is True
        root_api._script.send_image_to_device.assert_called_once_with(
            "dev1", "a.png", "/sdcard/AutoJS6/images", image_api=mock.ANY, overwrite=False)

    def test_send_image_overwrite_forwarded(self, root_api):
        """overwrite=True 透传到 ScriptAPI.send_image_to_device"""
        root_api._script.send_image_to_device = mock.Mock(return_value={
            "device_id": "dev1", "success": True,
            "path": "/sdcard/AutoJS6/images/a.png", "error": None,
        })
        result = root_api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images", overwrite=True)
        assert result["success"] is True
        root_api._script.send_image_to_device.assert_called_once_with(
            "dev1", "a.png", "/sdcard/AutoJS6/images", image_api=mock.ANY, overwrite=True)

    def test_send_image_overwrite_default_false(self, root_api):
        """缺省时透传 overwrite=False"""
        root_api._script.send_image_to_device = mock.Mock(return_value={
            "device_id": "dev1", "success": False,
            "path": None, "error": "x",
        })
        root_api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images")
        root_api._script.send_image_to_device.assert_called_once_with(
            "dev1", "a.png", "/sdcard/AutoJS6/images", image_api=mock.ANY, overwrite=False)

    def test_send_image_to_device_error_forwarded(self, root_api):
        """设备端失败时错误原样返回,不抛异常"""
        root_api._script.send_image_to_device = mock.Mock(return_value={
            "device_id": "dev1", "success": False,
            "path": None, "error": "upload 失败: 端点不存在",
        })
        result = root_api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images")
        assert result["success"] is False
        assert "端点不存在" in result["error"]


class TestRootAPIUploadFiles:
    """upload_files 转发层测试"""

    def test_upload_files_forwards(self, root_api):
        """device_id/target_dir 透传到 FileTransferAPI"""
        root_api._file.upload_files = mock.Mock(return_value={
            "success": True, "cancelled": False, "reason": None,
            "results": [{"name": "a.js", "size": 10, "path": "/sdcard/a.js", "error": None}],
        })
        result = root_api.upload_files("dev1", "/sdcard/Download")
        assert result["success"] is True
        root_api._file.upload_files.assert_called_once_with("dev1", "/sdcard/Download", overwrite=False)

    def test_upload_files_cancelled_forwarded(self, root_api):
        """取消状态原样透传"""
        root_api._file.upload_files = mock.Mock(return_value={
            "success": False, "cancelled": True, "reason": None, "results": [],
        })
        result = root_api.upload_files("dev1", "/sdcard/Download")
        assert result["cancelled"] is True

    def test_upload_files_overwrite_forwarded(self, root_api):
        """overwrite=True 透传到 FileTransferAPI"""
        root_api._file.upload_files = mock.Mock(return_value={
            "success": True, "cancelled": False, "reason": None,
            "results": [{"name": "a.js", "size": 10, "path": "/sdcard/a.js", "error": None}],
        })
        result = root_api.upload_files("dev1", "/sdcard/Download", overwrite=True)
        assert result["success"] is True
        root_api._file.upload_files.assert_called_once_with("dev1", "/sdcard/Download", overwrite=True)

    def test_upload_files_overwrite_default_false(self, root_api):
        """缺省时透传 overwrite=False"""
        root_api._file.upload_files = mock.Mock(return_value={
            "success": False, "cancelled": False, "reason": "x", "results": [],
        })
        root_api.upload_files("dev1", "/sdcard/Download")
        root_api._file.upload_files.assert_called_once_with("dev1", "/sdcard/Download", overwrite=False)


@pytest.fixture
def root_api_db(tmp_path):
    """带临时 SQLite 数据库的 _RootAPI（现有 root_api 是内存模式）"""
    with tempfile.TemporaryDirectory() as d:
        with tempfile.TemporaryDirectory() as img_d:
            api = _RootAPI(db_path=str(tmp_path / "test.db"), script_dir=d, image_dir=img_d)
            yield api
            api.close()


class TestRememberedPath:
    """路径记忆：settings 表持久化 + 转发层"""

    def test_set_get_roundtrip(self, root_api_db):
        """set 后 get 能往返读回（真实 sqlite）"""
        root_api_db.set_remembered_path("upload-target-dir", "/sdcard/Download")
        result = root_api_db.get_remembered_path("upload-target-dir")
        assert result["key"] == "upload-target-dir"
        assert result["value"] == "/sdcard/Download"

    def test_get_missing_returns_none(self, root_api_db):
        """不存在的 key 返回 value=None"""
        result = root_api_db.get_remembered_path("nope")
        assert result["key"] == "nope"
        assert result["value"] is None

    def test_get_forwarded_to_device(self, root_api):
        """get_remembered_path 透传到 DeviceAPI"""
        root_api._device.get_remembered_path = mock.Mock(return_value={"key": "k", "value": "v"})
        result = root_api.get_remembered_path("k")
        assert result["value"] == "v"
        root_api._device.get_remembered_path.assert_called_once_with("k")

    def test_set_forwarded_to_device(self, root_api):
        """set_remembered_path 透传到 DeviceAPI"""
        root_api._device.set_remembered_path = mock.Mock(return_value={"success": True})
        result = root_api.set_remembered_path("k", "/x")
        assert result["success"] is True
        root_api._device.set_remembered_path.assert_called_once_with("k", "/x")

    def test_memory_mode_graceful(self, root_api):
        """无 db（内存模式）：get 返回 value=None，set 不抛异常"""
        assert root_api.get_remembered_path("k")["value"] is None
        assert root_api.set_remembered_path("k", "/x")["success"] is True

    def test_restart_persists(self, tmp_path):
        """模拟应用重启：close 后用同一 db_path 重建 _RootAPI，记忆仍在"""
        with tempfile.TemporaryDirectory() as d:
            with tempfile.TemporaryDirectory() as img_d:
                db_path = str(tmp_path / "test.db")
                api1 = _RootAPI(db_path=db_path, script_dir=d, image_dir=img_d)
                api1.set_remembered_path("upload-target-dir", "/sdcard/Download")
                api1.close()
                api2 = _RootAPI(db_path=db_path, script_dir=d, image_dir=img_d)
                try:
                    result = api2.get_remembered_path("upload-target-dir")
                finally:
                    api2.close()
        assert result["value"] == "/sdcard/Download"
