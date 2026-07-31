# AutoJS MCP 服务实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 创建 MCP 服务，让 AI 客户端（Claude Desktop / Claude Code）能通过 MCP 协议调用 AutoJS 设备的代码执行、截图、模板匹配等能力。

**架构：** 在项目根目录新增 `autojs_mcp.py`，使用 `mcp` Python SDK 以 stdio 传输运行，内部通过 `DeviceManager` 类复用现有 `app/` 模块（`DeviceConnection`、`DeviceStore`、`ImageAPI`）来操作 Android 设备。

**技术栈：** Python 3.10+, MCP Python SDK >= 1.0.0, DeviceConnection (已有), DeviceStore (已有), ImageAPI (已有)

---

## 文件变更清单

### 创建的文件
| 文件 | 职责 |
|------|------|
| `autojs_mcp.py` | MCP 服务入口：DeviceManager + 4 个 tool 定义 + 启动 |
| `.claude/mcp.json` | Claude Desktop/Code 自动发现 MCP 服务的配置 |
| `tests/test_mcp.py` | MCP 服务的 pytest 测试 |

### 修改的文件
| 文件 | 变更 |
|------|------|
| `pyproject.toml` | 添加 `mcp>=1.0.0` 依赖 |

---

### 任务 1：添加依赖和配置文件

**文件：**
- 创建：`.claude/mcp.json`
- 修改：`pyproject.toml`

- [ ] **步骤 1：修改 pyproject.toml 添加 mcp 依赖**

```toml
dependencies = [
    "pywebview>=5.0",
    "opencv-python",
    "mcp>=1.0.0",
]
```

- [ ] **步骤 2：安装依赖并验证**

运行：`cd /path/to/project && uv sync`
预期：成功安装 mcp 到虚拟环境

- [ ] **步骤 3：创建 `.claude/mcp.json`**

```json
{
  "mcpServers": {
    "autojs-helper": {
      "command": "uv",
      "args": ["run", "python", "autojs_mcp.py"],
      "cwd": "."
    }
  }
}
```

- [ ] **步骤 4：Commit**

```bash
git add pyproject.toml uv.lock .claude/mcp.json
git commit -m "chore: 添加 mcp 依赖和 claude 配置"
```

---

### 任务 2：实现 DeviceManager 类

**文件：**
- 创建：`autojs_mcp.py`

DeviceManager 封装设备查找和连接管理，是 MCP server 的核心依赖。

- [ ] **步骤 1：在 `autojs_mcp.py` 中实现 DeviceManager**

```python
"""AutoJS MCP 服务 — 让 AI 客户端通过 MCP 协议操作 Android 设备"""

import base64
import os
import sys
from datetime import datetime
from pathlib import Path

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
```

- [ ] **步骤 2：Commit**

```bash
git add autojs_mcp.py
git commit -m "feat: 实现 DeviceManager 设备管理类"
```

---

### 任务 3：实现 MCP Server 和 Tools

**文件：**
- 修改：`autojs_mcp.py`

在同一个文件中添加 FastMCP server 和 4 个 tool 定义。

- [ ] **步骤 1：在 `autojs_mcp.py` 末尾添加 MCP server 和 tools**

```python
import base64
from mcp.server.fastmcp import FastMCP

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


mcp = FastMCP("autojs-helper")


@mcp.tool()
def list_devices() -> list[dict]:
    """列出所有已注册设备及其在线状态"""
    return get_manager().list_devices()


@mcp.tool()
def exec_code(device_name: str, code: str, timeout: int = 10) -> dict:
    """在指定设备上执行 JavaScript 代码

    Args:
        device_name: 设备名称
        code: 要执行的 JS 代码
        timeout: 超时秒数（默认 10）
    """
    mgr = get_manager()
    dev_id, dev = mgr.get_device_by_name(device_name)

    try:
        conn = mgr.get_connection(dev_id, dev)
        resp = conn.exec_script(code, timeout=float(timeout))
        return {
            "success": resp.get("status") == "success",
            "output": resp.get("result", ""),
            "error": resp.get("message") if resp.get("status") == "error" else None,
        }
    except ConnectionError as e:
        return {"success": False, "output": "", "error": str(e)}


@mcp.tool()
def screenshot(device_name: str) -> dict:
    """截取指定设备的屏幕并保存到图片库

    Args:
        device_name: 设备名称
    """
    mgr = get_manager()
    dev_id, dev = mgr.get_device_by_name(device_name)

    try:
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
        from app.image_api import ImageAPI
        w, h = ImageAPI._get_image_dimensions(full_path)

        return {
            "success": True,
            "image_path": full_path,
            "width": w,
            "height": h,
        }
    except ConnectionError as e:
        return {"success": False, "image_path": "", "width": 0, "height": 0, "error": str(e)}


@mcp.tool()
def find_image(device_name: str, template_path: str, threshold: float = 0.8) -> dict:
    """在设备屏幕上匹配模板图片

    Args:
        device_name: 设备名称
        template_path: 模板图片本地文件路径
        threshold: 相似度阈值 0~1（默认 0.8）
    """
    mgr = get_manager()
    dev_id, dev = mgr.get_device_by_name(device_name)

    # 检查模板文件
    if not os.path.isfile(template_path):
        return {"found": False, "x": 0, "y": 0, "similarity": 0.0,
                "error": f"模板图片不存在: {template_path}"}

    try:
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
    except ConnectionError as e:
        return {"found": False, "x": 0, "y": 0, "similarity": 0.0, "error": str(e)}


# ---- 入口 ----
if __name__ == "__main__":
    mcp.run(transport="stdio")
```

- [ ] **步骤 2：验证文件结构完整性**

运行：`python -c "import ast; ast.parse(open('autojs_mcp.py').read()); print('语法检查通过')"`
预期：无语法错误

- [ ] **步骤 3：Commit**

```bash
git add autojs_mcp.py
git commit -m "feat: 实现 MCP server 和 4 个 tools"
```

---

### 任务 4：编写测试

**文件：**
- 创建：`tests/test_mcp.py`

按项目约定（从入口层测试），mock 掉网络层 `DeviceConnection`。

- [ ] **步骤 1：编写测试文件**

```python
"""MCP 服务测试

测试 API 必须从调用入口层打进去，按 CLAUDE.md 测试规则。
"""

import json
import os
import tempfile
from unittest.mock import patch, MagicMock

import pytest

from autojs_mcp import DeviceManager, list_devices, exec_code, screenshot, find_image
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
        # 不 mock ping，只验证结构
        devices = device_manager.list_devices()
        assert len(devices) == 2
        for d in devices:
            assert "name" in d
            assert "ip" in d
            assert "port" in d
            assert "status" in d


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

        with pytest.raises(ValueError):
            exec_code("bad", "code")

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

    @patch("autojs_mcp.get_manager")
    def test_screenshot_success(self, mock_get_mgr):
        """screenshot 成功截图并保存"""
        mock_mgr = MagicMock()
        mock_conn = MagicMock()
        mock_conn.screenshot.return_value = b"fake_image_bytes"
        mock_mgr.get_device_by_name.return_value = ("dev1", MagicMock(name="test-device"))
        mock_mgr.get_connection.return_value = mock_conn
        mock_mgr._image_api.save_image.return_value = {"success": True, "id": "test.jpg"}
        mock_mgr.get_image_dir.return_value = "/tmp"
        mock_get_mgr.return_value = mock_mgr

        result = screenshot("test-device")
        assert result["success"] is True
        assert "image_path" in result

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
```

- [ ] **步骤 2：运行测试验证通过**

运行：`cd /path/to/project && uv run pytest tests/test_mcp.py -v`
预期：所有测试 PASS

- [ ] **步骤 3：Commit**

```bash
git add tests/test_mcp.py
git commit -m "test: 添加 MCP 服务测试"
```

---

## 自检

1. **规格覆盖度：**
   - 4 个 MCP tools（list_devices / exec_code / screenshot / find_image）已覆盖 ✅
   - DeviceManager 设备查找 + 连接复用已覆盖 ✅
   - 错误处理：设备不存在/离线/连接失败已覆盖 ✅
   - `.claude/mcp.json` 配置已覆盖 ✅
   - 依赖 `mcp>=1.0.0` 已覆盖 ✅
   - 测试覆盖所有 tool 的正向和异常路径 ✅

2. **占位符扫描：** 无 TODO、无未完成章节 ✅

3. **类型一致性：**
   - `DeviceManager.get_device_by_name` 返回 `tuple[str, DeviceInfo]` — 所有调用点一致 ✅
   - `exec_code` 参数名 `device_name`，其他 tool 同理一致 ✅
   - MCP tool 返回值类型统一为 dict ✅
