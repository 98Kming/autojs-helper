# AutoJS MCP 服务设计

## 1. 架构总览

```
┌──────────────────┐     stdio       ┌─────────────────────────────────┐
│  Claude Desktop  │ ◄──────────────►│  autojs_mcp.py                  │
│  / Claude Code   │                 │  (MCP Server, stdio transport)  │
└──────────────────┘                 │                                 │
                                     │  ┌───────────────────────────┐  │
                                     │  │ DeviceManager             │  │
                                     │  │  ├── DeviceStore (SQLite) │  │
                                     │  │  └── DeviceConnection     │──┼──► Android 设备
                                     │  └───────────────────────────┘  │
                                     └─────────────────────────────────┘
```

- 独立进程，不依赖 pywebview 桌面窗口
- 通过 stdio 传输与 AI 客户端通信
- 复用现有 `app/` 模块（`DeviceConnection`、`DeviceStore`）
- 零改动现有代码

## 2. 新增文件

```
autojs-helper/
├── autojs_mcp.py              # MCP 服务入口
└── .claude/
    └── mcp.json               # MCP 服务注册配置
```

## 3. MCP Tools

### 3.1 list_devices

列出所有已注册设备及其在线状态。

| 项 | 说明 |
|---|---|
| 输入 | 无 |
| 输出 | `[{name, ip, port, status, resolution?, latency?}]` |
| 流程 | 从 `DeviceStore` 加载设备 → 逐个 ping 检测状态 → 返回列表 |

### 3.2 exec_code

在指定设备上执行 JavaScript 代码。

| 项 | 说明 |
|---|---|
| 输入 | `device_name: str` — 设备名称<br>`code: str` — JS 代码<br>`timeout?: int` — 超时秒数，默认 10 |
| 输出 | `{success: bool, output: str, error?: str}` |
| 流程 | 按 name 查找设备 → 建立/复用连接 → `POST /exec` → 返回结果 |

### 3.3 screenshot

截取指定设备的屏幕。

| 项 | 说明 |
|---|---|
| 输入 | `device_name: str` — 设备名称 |
| 输出 | `{success: bool, image_path: str, width: int, height: int}` |
| 流程 | 按 name 查找设备 → `GET /screenshot` → 保存到图片库 → 返回文件路径 |

### 3.4 find_image

在设备屏幕上匹配模板图片。

| 项 | 说明 |
|---|---|
| 输入 | `device_name: str` — 设备名称<br>`template_path: str` — 模板图片本地路径<br>`threshold?: float` — 相似度阈值，默认 0.8 |
| 输出 | `{found: bool, x: int, y: int, similarity: float}` |
| 流程 | 读取模板图片 → base64 编码 → `POST /find-image` → 返回匹配坐标 |

## 4. 设备管理

### 4.1 DeviceManager 内部类

MCP server 内部维护一个 `DeviceManager`，封装设备查找和连接复用逻辑：

- 初始化时从 `DeviceStore` 加载持久化的设备列表
- 通过设备名查找设备（名称唯一）
- 连接按需建立，结果缓存复用（带心跳保活）
- 所有 MCP tool 通过 `DeviceManager` 访问设备

### 4.2 设备关联方式

用户通过设备名调用工具，`list_devices` 返回中包含 IP 和端口，方便 AI 确认目标设备。

## 5. 错误处理

| 场景 | 处理 |
|---|---|
| 设备离线 | MCP 返回错误 "设备 {name} 当前离线" |
| 设备不存在 | 返回 "未找到设备 {name}，可用设备: ..." 附带可用列表 |
| 代码执行超时 | timeout 参数控制，超时返回 partial output |
| 模板图片不存在 | 检查本地文件存在性，不存在则报错 |
| 连接失败 | 返回连接错误详情，AI 可再试 |

## 6. 启动与配置

`.claude/mcp.json`:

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

## 7. 依赖

在 `pyproject.toml` 中新增：

```
mcp>=1.0.0
```

## 8. 测试策略

复用现有测试框架 pytest，mock 网络层（`DeviceConnection`）。

测试文件：`tests/test_mcp.py`

测试用例：
- `test_list_devices` — 验证返回设备列表结构，包含 name/ip/port/status
- `test_exec_code` — 验证代码正确通过 `DeviceConnection.exec_script` 发送
- `test_screenshot` — 验证截图通过 `DeviceConnection.screenshot` 获取并保存
- `test_find_image` — 验证模板图片 base64 编码后发送到设备
- `test_device_not_found` — 传入不存在的设备名，验证错误信息
- `test_device_offline` — mock 设备离线场景，验证错误处理

## 9. 后续扩展

传输层与工具层解耦，后续切换为 SSE 传输只需修改 `transport` 参数，工具代码无需变动：
```python
app.run(transport="sse", host="0.0.0.0", port=8080)
```
