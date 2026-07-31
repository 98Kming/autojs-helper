# autojs-helper

AutoJS 设备管理工具,提供设备连接、脚本执行、截图、图像处理及 MCP 服务。

## MCP 配置

将以下配置添加到 Claude 等 AI 客户端的 MCP server 配置中。`--directory` 需填 `autojs_mcp.py` 所在目录的完整路径,在本机终端进入该目录执行 `pwd` 可查看:

```json
{
  "type": "stdio",
  "command": "uv",
  "args": [
    "--directory",
    "/path/to/autojs_mcp.py所在目录",
    "run",
    "python",
    "autojs_mcp.py"
  ]
}
```
