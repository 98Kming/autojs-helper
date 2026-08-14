# 设备端 autojs-server.js 部署指南

## 部署原理

设备端脚本通过 PC 的临时 HTTP 服务下发，而不是通过 MCP 直接写文件，原因：

1. **模板字符串嵌入文件内容会损坏脚本**：`"\r\n"` 等转义序列会被解析成真实控制字符，写入后报 `unterminated string literal`（首次部署踩过的坑）
2. **AutoJS 的 `files.writeBytes` 有字节损耗**：写入结果与源文件不一致（20566 → 20536 字节），不可靠
3. **MCP 参数传输 27KB+ 的 base64 有损耗风险**：多次写入结果不同
4. **可靠链路**：PC `http.server` 提供文件 → 设备端 `http.get` 下载字节流 → `java.io.FileOutputStream` 写入（字节精确）→ MD5 校验 → 优雅重启

## 快速使用

```bash
# 部署到单台设备（按设备库中的名称）
python deploy_server.py 8t

# 部署到多台设备
python deploy_server.py 1 8t

# 直接按 IP 部署（不查设备库）
python deploy_server.py --ip 192.168.44.1

# 部署到所有在线设备
python deploy_server.py --all

# 只更新文件、不重启 server（下次设备重启时生效）
python deploy_server.py 8t --no-restart
```

脚本自动完成：探测本机对设备的可达地址（IPv4/IPv6 按设备地址族匹配）→ 起临时 HTTP 服务 → 设备端下载写入 → MD5 校验（与本地对比）→ 重启 server → 等待恢复验证。

**双模式自动切换**：
1. **HTTP 下载模式**（默认）：设备主动从 PC 下载，速度快
2. **反向传输模式**（自动回退）：设备无法访问 PC（如跨运营商 IPv6 路由不可达）时，脚本改为通过 `/exec` 通道分块推送 base64（每块独立校验，失败自动重试该块），MD5 一致后重启——`--push` 可强制

```bash
# 设备访问不了 PC 时手动指定
python deploy_server.py 8t --push
```

常用参数：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--port` | 9319 | 设备端 server 端口 |
| `--http-port` | 8080 | PC 临时 HTTP 服务端口 |
| `--remote-path` | `/sdcard/脚本/autojs-server.js` | 设备端脚本路径 |
| `--script` | `autojs-server.js` | 本地脚本文件名 |
| `--db` | `~/.autojs-helper/devices.db` | 设备库路径 |
| `--push` | 关闭 | 强制反向传输模式 |

## 设备端端点(autojs-server.js 9319 端口)

| 端点 | 方法 | 说明 |
|---|---|---|
| `/ping` | GET | 心跳与设备信息 |
| `/info` | GET | 扩展设备信息(电量、WiFi 等) |
| `/exec` | POST | 执行 AutoJS 代码 |
| `/screenshot` | GET | 全屏截图(JPEG 二进制) |
| `/find-image` | POST | 屏幕匹配模板图 |
| `/ocr` | POST | 文字识别(截图或指定图片) |
| `/upload?dir=<URL编码目录>&name=<URL编码文件名>` | POST | 上传图片到设备存储(body 为原始字节),同名自动重名 `xxx_1.png` |

`/upload` 用于「发送图片到设备」功能：PC 把图片库图片二进制直传保存到设备目录，设备端脚本可 `images.read(path)` 本地引用。旧版设备端无此端点，调用返回 404，需重新部署。

## 手动流程（脚本不可用时的备选）

1. **PC 起 HTTP 服务**（项目根目录）：
   ```bash
   # 设备是 IPv4 网络
   python -m http.server 8080 --bind 0.0.0.0
   # 设备是 IPv6 网络（如移动网络设备），绑双栈
   python -m http.server 8080 --bind ::
   ```
2. **在 AutoJS 中新建脚本**，粘贴下载代码（把 `<PC地址>` 换成 PC 对设备可达的地址；IPv6 用 `[地址]` 包裹）：

   ```js
   var resp = http.get("http://<PC地址>:8080/autojs-server.js");
   var bytes = resp.body.bytes();
   var fos = new java.io.FileOutputStream("/sdcard/脚本/autojs-server.js");
   fos.write(bytes);
   fos.close();
   toast("写入 " + bytes.length + " 字节");
   ```

3. **重启 server**：在设备端执行

   ```js
   var e = engines.execScriptFile("/sdcard/脚本/autojs-server.js");
   java.lang.Thread.sleep(1500);
   events.emit("exit");  // 触发旧引擎优雅退出，新引擎端口重试后接管
   ```

## 故障排查

| 现象 | 原因与处理 |
|---|---|
| 下载失败（HTTP 404） | PC 服务目录不对，确认在项目根目录（含 autojs-server.js）启动 |
| 下载超时/连接拒绝 | Windows 防火墙拦截 8080 入站；确认 PC 与设备网络互通（`list_devices` 显示 online 仅代表 PC→设备方向可达，设备→PC 方向可能被拦） |
| 写入字节数与本地不一致 | 不要用 `files.writeBytes`，确认走 `java.io.FileOutputStream` |
| 重启后连接失败 | 新引擎端口绑定重试窗口（10 次 × 2 秒）可能耗尽，等旧引擎退出后再手动运行脚本；或在旧引擎退出前 20 秒内完成"启动新引擎" |
| MD5 校验不一致 | 用 `md5sum`（本地）与设备端 `java.security.MessageDigest` 对比定位 |
| HTTP 下载失败但 MCP 在线 | 设备→PC 方向网络不可达（如跨运营商 IPv6 ENETUNREACH），自动回退反向传输模式即可 |

## 已验证设备（2026-08-05）

| 设备 | 网络 | 脚本路径 |
|---|---|---|
| 1 | IPv4 局域网（192.168.44.x） | `/sdcard/脚本/autojs-server.js` |
| 8t | IPv6 公网（移动 240a） | `/sdcard/脚本/autojs-server.js` |
