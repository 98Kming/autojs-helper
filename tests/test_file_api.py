"""FileTransferAPI 测试

mock 文件对话框与 DeviceConnection.upload_file，不依赖真实设备。
"""

import os
import tempfile
from unittest import mock

import pytest

from app.file_api import FileTransferAPI
from app.script_api import ScriptAPI
from app.store import DeviceStore


@pytest.fixture
def api_pair(tmp_path):
    """返回 (file_api, script_api)，script_api 持有 mock 连接，store 为临时 DeviceStore"""
    with tempfile.TemporaryDirectory() as d:
        script_api = ScriptAPI(script_dir=d)
        store = DeviceStore(str(tmp_path / "test.db"))
        file_api = FileTransferAPI(script_api, store=store)
        yield file_api, script_api


def _register_conn(script_api, device_id="dev1", upload_result=None):
    conn = mock.Mock()
    if upload_result is not None:
        conn.upload_file.return_value = upload_result
    script_api._connections[device_id] = conn
    return conn


class TestUploadFiles:
    def test_upload_success_multiple(self, api_pair, tmp_path):
        """多文件全部上传成功，results 含 name/size/path"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/sdcard/Download/a.js"})
        f1 = tmp_path / "a.js"
        f1.write_bytes(b"hello" * 10)
        f2 = tmp_path / "b.txt"
        f2.write_bytes(b"world")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f1), str(f2))

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is True
        assert result["cancelled"] is False
        assert result["reason"] is None
        assert len(result["results"]) == 2
        assert result["results"][0] == {
            "name": "a.js", "size": 50, "path": "/sdcard/Download/a.js", "error": None,
        }
        assert result["results"][1]["name"] == "b.txt"
        assert conn.upload_file.call_count == 2
        # data 参数是文件原始字节
        assert conn.upload_file.call_args_list[0][0] == ("/sdcard/Download", "a.js", b"hello" * 10)

    def test_upload_partial_failure(self, api_pair, tmp_path):
        """单文件失败不中断后续文件，success=false，results 含 error"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api)
        conn.upload_file.side_effect = [
            {"success": False, "path": None, "error": "创建目录失败"},
            {"success": True, "path": "/sdcard/Download/ok.txt"},
        ]
        f1 = tmp_path / "fail.txt"
        f1.write_bytes(b"x")
        f2 = tmp_path / "ok.txt"
        f2.write_bytes(b"y")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f1), str(f2))

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert result["results"][0]["error"] == "创建目录失败"
        assert result["results"][1]["error"] is None
        assert result["results"][1]["path"] == "/sdcard/Download/ok.txt"

    def test_upload_connection_error(self, api_pair, tmp_path):
        """ConnectionError 记录到 results 而不中断"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api)
        conn.upload_file.side_effect = ConnectionError("upload 超时")
        f1 = tmp_path / "a.js"
        f1.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f1),)

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert "超时" in result["results"][0]["error"]

    def test_cancelled_dialog(self, api_pair):
        """用户取消文件选择 → cancelled=true"""
        file_api, script_api = api_pair
        _register_conn(script_api)
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = None

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert result["cancelled"] is True
        assert result["results"] == []

    def test_empty_target_dir(self, api_pair):
        """目标目录为空 → 返回 reason 错误，不弹对话框"""
        file_api, script_api = api_pair
        _register_conn(script_api)
        with mock.patch("app.file_api.webview") as mock_webview:
            result = file_api.upload_files("dev1", "  ")

        assert result["success"] is False
        assert "目录" in result["reason"]
        mock_webview.windows[0].create_file_dialog.assert_not_called()

    def test_device_offline_raises(self, api_pair):
        """设备不在线 → ValueError"""
        file_api, _ = api_pair
        with pytest.raises(ValueError, match="不在线或不存在"):
            file_api.upload_files("nope", "/sdcard/Download")

    def test_both_dialogs_fail_returns_cancelled(self, api_pair):
        """webview 与 tkinter 对话框都抛异常 → cancelled=true 不抛异常，tkinter root 被销毁"""
        file_api, script_api = api_pair
        _register_conn(script_api)
        fake_root = mock.Mock()
        with mock.patch("app.file_api.webview") as mock_webview, \
                mock.patch("tkinter.Tk", return_value=fake_root), \
                mock.patch("tkinter.filedialog.askopenfilenames", side_effect=RuntimeError("no display")):
            mock_webview.windows[0].create_file_dialog.side_effect = RuntimeError("webview 不可用")

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert result["cancelled"] is True
        assert result["results"] == []
        fake_root.destroy.assert_called_once()

    def test_file_missing_skips(self, api_pair, tmp_path):
        """选中的文件不存在 → 记录 error 不中断"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/x/y.js"})
        ghost = tmp_path / "ghost.js"
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(ghost),)

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert result["results"][0]["error"] == "文件不存在"
        conn.upload_file.assert_not_called()

    def test_file_unreadable_records_error(self, api_pair, tmp_path):
        """文件存在但不可读（getsize 抛 OSError）→ 记录 error 不中断后续文件"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/x/ok.txt"})
        f1 = tmp_path / "locked.bin"
        f1.write_bytes(b"secret")
        f2 = tmp_path / "ok.txt"
        f2.write_bytes(b"y")
        real_getsize = os.path.getsize

        def fake_getsize(path):
            if path == str(f1):
                raise OSError("权限不足")
            return real_getsize(path)

        with mock.patch("app.file_api.webview") as mock_webview, \
                mock.patch("app.file_api.os.path.getsize", side_effect=fake_getsize):
            mock_webview.windows[0].create_file_dialog.return_value = (str(f1), str(f2))

            result = file_api.upload_files("dev1", "/sdcard/Download")

        assert result["success"] is False
        assert result["results"][0] == {
            "name": "locked.bin", "size": 0, "path": None, "error": "权限不足",
        }
        assert result["results"][1]["error"] is None
        assert result["results"][1]["path"] == "/x/ok.txt"
        assert conn.upload_file.call_count == 1


class TestUploadFilesPathMemory:
    """记住上次文件选择目录（settings 表）"""

    def _preset(self, api_pair, directory):
        """预置 store 中的上次目录"""
        file_api, _ = api_pair
        file_api._store.set_setting("file-pick-last-dir", directory)

    def test_initial_directory_from_store(self, api_pair, tmp_path):
        """store 已有目录 → create_file_dialog 收到 directory"""
        file_api, script_api = api_pair
        self._preset(api_pair, str(tmp_path))
        # FileTransferAPI 在构造时读取 store，预置后重建以模拟上次会话已写入目录
        file_api = FileTransferAPI(script_api, store=file_api._store)
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True,
            directory=str(tmp_path))

    def test_no_stored_dir_no_initial_directory(self, api_pair, tmp_path):
        """store 无记录 → directory=''"""
        file_api, script_api = api_pair
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True, directory="")

    def test_stored_dir_missing_ignored(self, api_pair, tmp_path):
        """store 中目录已不存在 → 视为空，directory=''"""
        file_api, script_api = api_pair
        ghost = tmp_path / "gone"
        self._preset(api_pair, str(ghost))
        # 同 test_initial_directory_from_store：构造时读取 store，预置后重建
        file_api = FileTransferAPI(script_api, store=file_api._store)
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True, directory="")

    def test_selection_persists_last_dir(self, api_pair, tmp_path):
        """选择文件后 store 写入新目录（第一个文件的 dirname）"""
        file_api, script_api = api_pair
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        subdir = tmp_path / "sub"
        subdir.mkdir()
        f = subdir / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        assert file_api._store.get_setting("file-pick-last-dir") == str(subdir)

    def test_cancel_keeps_store(self, api_pair):
        """取消选择 → store 不写入"""
        file_api, script_api = api_pair
        _register_conn(script_api)
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = None
            result = file_api.upload_files("dev1", "/sdcard/Download")
        assert result["cancelled"] is True
        assert file_api._store.get_setting("file-pick-last-dir") is None

    def test_no_store_graceful(self, api_pair, tmp_path):
        """无 store（内存模式）：directory='' 且选择文件后不写入"""
        _, script_api = api_pair
        file_api = FileTransferAPI(script_api)  # 不传 store
        _register_conn(script_api, upload_result={"success": True, "path": "/x/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard/Download")
        mock_webview.windows[0].create_file_dialog.assert_called_once_with(
            mock_webview.FileDialog.OPEN, allow_multiple=True, directory="")


class TestUploadFilesOverwrite:
    """upload_files overwrite 参数透传到 conn.upload_file"""

    def test_overwrite_forwarded_to_conn(self, api_pair, tmp_path):
        """overwrite=True 时 conn.upload_file 收到 overwrite=True"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/sdcard/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard", overwrite=True)
        conn.upload_file.assert_called_once_with("/sdcard", "a.js", b"x", overwrite=True)

    def test_overwrite_default_false(self, api_pair, tmp_path):
        """缺省时 conn.upload_file 收到 overwrite=False"""
        file_api, script_api = api_pair
        conn = _register_conn(script_api, upload_result={"success": True, "path": "/sdcard/a.js"})
        f = tmp_path / "a.js"
        f.write_bytes(b"x")
        with mock.patch("app.file_api.webview") as mock_webview:
            mock_webview.windows[0].create_file_dialog.return_value = (str(f),)
            file_api.upload_files("dev1", "/sdcard")
        conn.upload_file.assert_called_once_with("/sdcard", "a.js", b"x", overwrite=False)
