"""_RootAPI 转发层测试

按 CLAUDE.md 规则，测试 API 必须从调用入口层（_RootAPI/main.py）打进去，
不能跳过转发层直接测实现层（ScriptAPI）。转发层是参数透传和异常处理最容易遗漏的地方。
"""

import tempfile

import pytest

from main import _RootAPI


@pytest.fixture
def root_api():
    with tempfile.TemporaryDirectory() as d:
        api = _RootAPI(script_dir=d)
        yield api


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
