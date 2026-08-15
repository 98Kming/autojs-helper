# 发送图片到设备 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。
>
> **Commit 约定：** 本项目的 Git 规则是「不自动 commit，除非 k 明确要求；提交前先展示变更摘要」。每个任务最后的 Commit 步骤必须：先向 k 展示 `git status`/`git diff` 摘要 → 获得确认后才 `git commit`。

**目标：** 图片列表新增「发送图片到设备」功能，把图片库图片经设备端新端点 `POST /upload` 二进制直传保存到设备存储，供脚本 `images.read(path)` 本地引用。

**架构：** 设备端 autojs-server.js 重构连接处理（InputStream 直接读字节，绕过 BufferedReader 预缓冲）并新增 `/upload` 端点；PC 端 connection.py → script_api.py → main.py 三层透传；前端批量操作栏 + 右键菜单入口，目标设备沿用勾选设备、目录弹窗输入。

**技术栈：** Python 3（urllib）、AutoJS6 Rhino（Java InputStream/FileOutputStream）、Vue3 + Element Plus、pytest、vitest。

**规格：** `docs/superpowers/specs/2026-08-12-send-image-to-device-design.md`

---

## 文件结构

| 文件 | 变更 | 职责 |
|---|---|---|
| `tests/test_api.py` | 修改 | MockAutoJSHandler 新增 `/upload` 路由 + `upload_file` 测试 |
| `app/connection.py` | 修改 | 新增 `DeviceConnection.upload_file()`：构造 query、发送原始字节 POST |
| `tests/test_script_api.py` | 修改 | Handler 新增 `/upload` 路由 + `send_image_to_device` 测试 |
| `app/script_api.py` | 修改 | 新增 `ScriptAPI.send_image_to_device()`：读图 → base64 解码 → 上传 |
| `tests/test_root_api.py` | 修改 | `_RootAPI.send_image_to_device` 转发断言（入口层回归重点） |
| `main.py` | 修改 | 新增 `_RootAPI.send_image_to_device()` 转发（注入 image_api） |
| `autojs-server.js` | 修改 | handleConnection 重构 + `handleUpload` 新端点 |
| `frontend/src/pywebview.d.ts` | 修改 | `send_image_to_device` 类型声明 |
| `frontend/src/components/ImageModule.vue` | 修改 | 批量按钮 + 右键菜单项 + 发送逻辑 |
| `frontend/src/components/ImageModule.test.ts` | 修改 | 按钮/菜单项存在性测试 |
| `docs/device-deploy.md` | 修改 | 端点说明更新 |

后端层与前端各自 TDD；设备端 JS 无自动化测试框架，改完用 `node --check` 验证语法，行为靠真机验收。

---

### 任务 1：DeviceConnection.upload_file（connection 层）

**文件：**
- 修改：`app/connection.py`（`DeviceConnection` 类内，`ocr` 方法之后、`get_device_info` 之前）
- 测试：`tests/test_api.py`

- [ ] **步骤 1：编写失败的测试**

在 `tests/test_api.py` 的 `MockAutoJSHandler.do_POST` 中新增 `/upload` 路由（放在 `/ocr` 分支之后）：

```python
        elif self.path.startswith("/upload?"):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            type(self).upload_log.append((self.path, body))
            if self.upload_status == 200:
                data = json.dumps({"success": True, "path": "/sdcard/AutoJS6/images/test.png"}).encode("utf-8")
            else:
                data = json.dumps({"success": False, "error": "端点不存在"}).encode("utf-8")
            self._send_json(self.upload_status, data)
```

类变量新增（`find_log` 附近）：

```python
    upload_status: int = 200
    upload_log: list = []  # 记录收到的 (path, body_bytes)
```

`mock_server` fixture 重置处新增（`MockAutoJSHandler.find_log.clear()` 附近）：

```python
    MockAutoJSHandler.upload_status = 200
    MockAutoJSHandler.upload_log.clear()
```

文件末尾新增测试类：

```python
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
```

- [ ] **步骤 2：运行测试验证失败**

运行：`pytest tests/test_api.py -v -k UploadFile`
预期：FAIL，报错 `AttributeError: 'DeviceConnection' object has no attribute 'upload_file'`（MockAutoJSHandler 的 `/upload` 路由因 404 分支生效，测试断言失败同样视为未通过）

- [ ] **步骤 3：编写最少实现代码**

`app/connection.py` 顶部 import 增加 `urllib.parse.quote`（现有 `import urllib.request` 附近）：

```python
from urllib.parse import quote
```

`DeviceConnection` 类新增方法（`ocr` 方法之后）：

```python
    def upload_file(self, target_dir: str, filename: str, data: bytes,
                    timeout: float = 60.0) -> dict:
        """POST /upload 上传图片到设备存储

        Args:
            target_dir: 设备端目标目录（绝对路径）
            filename: 目标文件名
            data: 图片原始字节
            timeout: 超时秒数（大图传输预留）

        Returns:
            dict: {"success": True, "path": "..."}
                  或 {"success": False, "error": "..."}

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/upload?dir={quote(target_dir, safe='')}&name={quote(filename, safe='')}"
        try:
            req = urllib.request.Request(url, data=data, method="POST")
            req.add_header("Content-Type", "application/octet-stream")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = json.loads(e.read().decode("utf-8", errors="replace")).get("error", "")
            except Exception:
                pass
            msg = detail or f"HTTP {e.code}"
            raise ConnectionError(f"upload 失败: {msg}") from e
        except Exception as e:
            raise ConnectionError(f"upload 失败: {e}") from e
```

注意：`quote(target_dir, safe='')` 把目录中的 `/` 也编码，设备端 `decodeURIComponent` 解码后还原完整路径。

- [ ] **步骤 4：运行测试验证通过**

运行：`pytest tests/test_api.py -v -k UploadFile`
预期：PASS，4 个测试全绿

- [ ] **步骤 5：Commit（需 k 确认）**

```bash
git add tests/test_api.py app/connection.py
git commit -m "feat: DeviceConnection.upload_file 支持原始字节上传图片到设备"
```

---

### 任务 2：ScriptAPI.send_image_to_device（script_api 层）

**文件：**
- 修改：`app/script_api.py`
- 测试：`tests/test_script_api.py`

- [ ] **步骤 1：编写失败的测试**

`tests/test_script_api.py` 的局部 `Handler.do_POST` 新增 `/upload` 路由（`/ocr` 分支之后）：

```python
            elif self.path.startswith("/upload?"):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                type(self).upload_log.append((self.path, body))
                data = json.dumps({
                    "success": True,
                    "path": "/sdcard/AutoJS6/images/template.png",
                }).encode()
                self._send_json(200, data)
```

`Handler` 类变量新增（`find_log` 附近）：

```python
        upload_log: list = []  # 记录收到的 (path, body_bytes)
```

`TestCodeExec` 类新增测试（`test_ocr_on_device_connection_error` 之后）：

```python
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

    def test_send_image_to_device_image_missing(self, api, mock_server):
        """图片不存在返回失败而非抛异常"""
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "missing.png", "/sdcard/AutoJS6/images", image_api=image_api_fixture_placeholder())
        assert result["success"] is False
        assert result["error"] is not None

    def test_send_image_to_device_no_image_api(self, api, mock_server):
        """缺 image_api 返回明确错误"""
        host, port, _ = mock_server
        api.add_device_connection("dev1", host, port)
        result = api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images")
        assert result["success"] is False
        assert result["error"] == "缺少 image_api"

    def test_send_image_to_device_connection_error(self, api, mock_server):
        """连接失败返回错误 dict 而非抛异常"""
        host, port, _ = mock_server
        api.add_device_connection("dev2", "127.0.0.1", 1)
        result = api.send_image_to_device("dev2", "a.png", "/sdcard/AutoJS6/images", image_api=image_api_fixture_placeholder())
        assert result["success"] is False
        assert result["error"] is not None
```

注意：上面两处 `image_api_fixture_placeholder()` 是占位——实现时直接传测试方法签名里的 `image_api` fixture（`test_send_image_to_device_image_missing(self, api, mock_server, image_api)`、`test_send_image_to_device_connection_error(self, api, mock_server, image_api)`），并把方法签名补上 `image_api` 参数。

- [ ] **步骤 2：运行测试验证失败**

运行：`pytest tests/test_script_api.py -v -k send_image`
预期：FAIL，报错 `AttributeError: 'ScriptAPI' object has no attribute 'send_image_to_device'`

- [ ] **步骤 3：编写最少实现代码**

`app/script_api.py` 顶部增加 `import base64`（现有 `import time` 附近）。

`ScriptAPI` 类新增方法（`find_image_on_device` 方法之后、`ocr_on_device` 之前）：

```python
    def send_image_to_device(self, device_id: str, img_id: str, target_dir: str,
                             image_api: ImageAPI | None = None,
                             timeout: float = 60.0) -> dict:
        """将图片库中的图片上传到设备存储

        Args:
            device_id: 设备 ID
            img_id: 图片 ID（即图片库文件名）
            target_dir: 设备端目标目录（绝对路径）
            image_api: ImageAPI 实例（用于读取图片数据）

        Returns:
            dict: {"device_id", "success", "path", "error"}
        """
        conn = self._connections.get(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")

        if not image_api:
            return {
                "device_id": device_id, "success": False,
                "path": None, "error": "缺少 image_api",
            }

        img_result = image_api.get_image_data(img_id)
        if not img_result["success"]:
            return {
                "device_id": device_id, "success": False,
                "path": None, "error": img_result.get("reason", "图片读取失败"),
            }

        data_url = img_result["dataUrl"]
        b64 = data_url.split(",", 1)[1] if "," in data_url else data_url
        try:
            raw = base64.b64decode(b64)
        except ValueError:
            return {
                "device_id": device_id, "success": False,
                "path": None, "error": "图片数据解码失败",
            }

        try:
            resp = conn.upload_file(target_dir, img_id, raw, timeout=timeout)
            return {
                "device_id": device_id,
                "success": resp.get("success", False),
                "path": resp.get("path"),
                "error": None if resp.get("success", False) else resp.get("error"),
            }
        except ConnectionError as e:
            return {
                "device_id": device_id, "success": False,
                "path": None, "error": str(e),
            }
```

- [ ] **步骤 4：运行测试验证通过**

运行：`pytest tests/test_script_api.py -v -k send_image`
预期：PASS，5 个测试全绿

- [ ] **步骤 5：Commit（需 k 确认）**

```bash
git add tests/test_script_api.py app/script_api.py
git commit -m "feat: ScriptAPI.send_image_to_device 读图并上传到设备存储"
```

---

### 任务 3：_RootAPI 转发（入口层）

**文件：**
- 修改：`main.py`
- 测试：`tests/test_root_api.py`

- [ ] **步骤 1：编写失败的测试**

`tests/test_root_api.py` 末尾新增测试类（`TestRootAPIFindImage` 之后）：

```python
class TestRootAPISendImage:
    """send_image_to_device 转发层测试（入口层回归重点）"""

    def test_send_image_to_device_forwards(self, root_api):
        """device_id/img_id/target_dir 透传，image_api 注入 self._image"""
        root_api._script.send_image_to_device = mock.Mock(return_value={
            "device_id": "dev1", "success": True,
            "path": "/sdcard/AutoJS6/images/a.png", "error": None,
        })
        result = root_api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images")
        assert result["success"] is True
        root_api._script.send_image_to_device.assert_called_once_with(
            "dev1", "a.png", "/sdcard/AutoJS6/images", image_api=mock.ANY)

    def test_send_image_to_device_error_forwarded(self, root_api):
        """设备端失败时错误原样返回，不抛异常"""
        root_api._script.send_image_to_device = mock.Mock(return_value={
            "device_id": "dev1", "success": False,
            "path": None, "error": "upload 失败: 端点不存在",
        })
        result = root_api.send_image_to_device("dev1", "a.png", "/sdcard/AutoJS6/images")
        assert result["success"] is False
        assert "端点不存在" in result["error"]
```

- [ ] **步骤 2：运行测试验证失败**

运行：`pytest tests/test_root_api.py -v -k SendImage`
预期：FAIL，报错 `AttributeError: '_RootAPI' object has no attribute 'send_image_to_device'`

- [ ] **步骤 3：编写最少实现代码**

`main.py` 中 `ocr_on_device` 转发方法之后、`# ---- ScriptAPI 转发 ----` 之前新增：

```python
    def send_image_to_device(self, device_id: str, img_id: str, target_dir: str) -> dict:
        return self._script.send_image_to_device(device_id, img_id, target_dir,
                                                 image_api=self._image)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`pytest tests/test_root_api.py -v -k SendImage`
预期：PASS，2 个测试全绿

- [ ] **步骤 5：全量回归**

运行：`pytest tests/`
预期：PASS，全部测试通过（含既有 find_image/ocr/截图等）

- [ ] **步骤 6：Commit（需 k 确认）**

```bash
git add tests/test_root_api.py main.py
git commit -m "feat: _RootAPI 转发 send_image_to_device 并注入 image_api"
```

---

### 任务 4：设备端 autojs-server.js /upload 端点

**文件：**
- 修改：`autojs-server.js`

- [ ] **步骤 1：新增字节读取工具函数**

在 `readBody` 函数之后新增（替代原 BufferedReader 读取路径）：

```javascript
/** 从 InputStream 逐行读（\r\n 结尾），EOF 时返回 null */
function readLine(inputStream) {
    var buf = [];
    var b;
    while ((b = inputStream.read()) !== -1) {
        if (b === 10) break;
        if (b !== 13) buf.push(b);
    }
    if (b === -1 && buf.length === 0) return null;
    var arr = java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE, buf.length);
    for (var i = 0; i < buf.length; i++) arr[i] = buf[i];
    return new java.lang.String(arr, "UTF-8");
}

/** 从 InputStream 读满 contentLength 字节，返回 byte[]（提前 EOF 时截断） */
function readBodyBytes(inputStream, contentLength) {
    if (!contentLength || contentLength <= 0) return null;
    var bytes = java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE, contentLength);
    var total = 0;
    while (total < contentLength) {
        var n = inputStream.read(bytes, total, contentLength - total);
        if (n < 0) break; // EOF 提前到达
        total += n;
    }
    if (total < contentLength) {
        var truncated = java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE, total);
        for (var i = 0; i < total; i++) truncated[i] = bytes[i];
        return truncated;
    }
    return bytes;
}
```

注意：这是本次最关键的重构——原 `handleConnection` 用 `BufferedReader` 读请求头，其预缓冲会吃掉二进制 body 的前几个字节，上传图片会损坏。

- [ ] **步骤 2：新增 handleUpload**

在 `handleOcr` 之后、`handle404` 之前新增：

```javascript
function handleUpload(outputStream, query, inputStream, contentLength) {
    try {
        var params = {};
        if (query) {
            var pairs = query.split("&");
            for (var i = 0; i < pairs.length; i++) {
                var kv = pairs[i].split("=");
                if (kv.length === 2) {
                    params[decodeURIComponent(kv[0])] = decodeURIComponent(kv[1]);
                }
            }
        }
        var dir = params.dir || "";
        var name = params.name || "";
        if (!dir || dir.charAt(0) !== "/") {
            sendJson(outputStream, 400, { success: false, error: "dir 必须为绝对路径" });
            return;
        }
        if (!name || name.indexOf("/") >= 0 || name.indexOf("..") >= 0) {
            sendJson(outputStream, 400, { success: false, error: "非法文件名" });
            return;
        }

        var dirFile = new java.io.File(dir);
        if (!dirFile.exists() && !dirFile.mkdirs()) {
            sendJson(outputStream, 500, { success: false, error: "创建目录失败: " + dir });
            return;
        }

        // 同名自动重名：test.png -> test_1.png -> test_2.png
        var base = name;
        var ext = "";
        var dot = name.lastIndexOf(".");
        if (dot > 0) {
            base = name.substring(0, dot);
            ext = name.substring(dot);
        }
        var idx = 1;
        var finalName = name;
        var target = new java.io.File(dirFile, finalName);
        while (target.exists()) {
            finalName = base + "_" + idx + ext;
            target = new java.io.File(dirFile, finalName);
            idx++;
        }

        var fos = new java.io.FileOutputStream(target);
        var written = 0;
        var buffer = java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE, 65536);
        try {
            while (written < contentLength) {
                var n = inputStream.read(buffer, 0, 65536);
                if (n < 0) break;
                fos.write(buffer, 0, n);
                written += n;
            }
        } finally {
            fos.close();
        }

        if (written !== contentLength) {
            target.delete();
            sendJson(outputStream, 500, { success: false, error: "上传不完整: " + written + "/" + contentLength });
            return;
        }
        sendJson(outputStream, 200, { success: true, path: dir + "/" + finalName });
    } catch (e) {
        sendJson(outputStream, 500, { success: false, error: e.message || String(e) });
    }
}
```

- [ ] **步骤 3：重构 handleConnection**

将整个 `handleConnection` 函数替换为：

```javascript
function handleConnection(socket) {
    var inputStream = null;
    var outputStream = null;
    try {
        socket.setSoTimeout(10000); // 客户端读超时 10 秒，防止慢连接挂起线程
        socket.setTcpNoDelay(true); // 禁用 Nagle，避免大块写入时等待 ACK
        socket.setSendBufferSize(1024 * 1024); // 1MB 发送缓冲区
        inputStream = socket.getInputStream();
        outputStream = socket.getOutputStream();

        var requestLine = readLine(inputStream);
        if (!requestLine) { socket.close(); return; }

        var parts = requestLine.split(" ");
        if (parts.length < 2) { socket.close(); return; }

        var method = parts[0].toUpperCase();
        var fullPath = parts[1];

        // 分离路由路径与 query（/upload 的 dir/name 参数在 query 中）
        var routePath = fullPath;
        var query = null;
        var qIdx = fullPath.indexOf("?");
        if (qIdx >= 0) {
            routePath = fullPath.substring(0, qIdx);
            query = fullPath.substring(qIdx + 1);
        }

        var headers = {};
        var line;
        while ((line = readLine(inputStream)) !== null && line.length > 0) {
            var colon = line.indexOf(":");
            if (colon > 0) {
                headers[line.substring(0, colon).trim().toLowerCase()] =
                    line.substring(colon + 1).trim();
            }
        }

        var cl = parseInt(headers["content-length"] || "0");
        if (isNaN(cl) || cl < 0) {
            sendTextResponse(outputStream, 400, "Bad Request", "text/plain", "Invalid Content-Length");
            socket.close();
            return;
        }

        if (routePath === "/upload" && method === "POST") {
            // 二进制直传：不经字符串转换
            handleUpload(outputStream, query, inputStream, cl);
        } else {
            var bodyBytes = readBodyBytes(inputStream, cl);
            var body = bodyBytes ? new java.lang.String(bodyBytes, "UTF-8") : "";
            route(method, routePath, outputStream, body, headers);
        }
    } catch (e) {
        log(TAG + " 请求处理异常: " + e);
    } finally {
        try { if (outputStream) outputStream.close(); } catch (e) {}
        try { if (inputStream) inputStream.close(); } catch (e) {}
        try { socket.close(); } catch (e) {}
    }
}
```

注意：
1. 删除原函数中 `BufferedReader`/`InputStreamReader` 的 import 用途后，顶部 `importClass(java.io.BufferedReader)`、`importClass(java.io.InputStreamReader)` 两行已无引用——一并删除；`importClass(java.io.InputStream)`、`importClass(java.io.OutputStream)` 仍被引用，保留
2. `readBody` 函数（字符版）已无调用方，一并删除
3. 原 `route()` 中 `/upload` 不会走到（已在 handleConnection 分支处理），无需改 route

- [ ] **步骤 4：语法验证**

运行：`node --check autojs-server.js`
预期：无输出、退出码 0

- [ ] **步骤 5：Commit（需 k 确认）**

```bash
git add autojs-server.js
git commit -m "feat: 设备端新增 /upload 端点，InputStream 直读字节上传图片"
```

---

### 任务 5：前端发送入口与逻辑

**文件：**
- 修改：`frontend/src/pywebview.d.ts`
- 修改：`frontend/src/components/ImageModule.vue`
- 测试：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：pywebview.d.ts 类型声明**

`frontend/src/pywebview.d.ts` 中 `ocr_on_device` 声明之后新增：

```typescript
        // 发送到设备
        send_image_to_device: (device_id: string, img_id: string, target_dir: string) => Promise<{
          device_id: string; success: boolean; path?: string | null; error?: string | null
        }>
```

- [ ] **步骤 2：前端测试（按钮/菜单项存在）**

`frontend/src/components/ImageModule.test.ts` 的 `beforeEach` mock 中新增：

```typescript
      send_image_to_device: vi.fn().mockResolvedValue({ device_id: '', success: true, path: null, error: null }),
```

`describe('ImageModule - 表格自适应高度')` 内新增用例：

```typescript
  it('批量操作栏包含「发送到设备」按钮', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()

    expect(wrapper.find('.batch-bar').text()).toContain('发送到设备')
  })

  it('右键菜单包含「发送到设备」项', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const table = wrapper.findComponent({ ref: 'tableRef' })
    const row = { id: '1', name: 'a.png' }
    await table.vm.$emit('row-contextmenu', row, null, { preventDefault: () => {}, clientX: 100, clientY: 100 })
    await nextTick()

    expect(wrapper.find('.context-menu').text()).toContain('发送到设备')
  })
```

- [ ] **步骤 3：运行前端测试验证失败**

在 `frontend/` 目录运行：`npm test`
预期：FAIL，`AssertionError: expected ... to contain '发送到设备'`（菜单/按钮尚未实现）

- [ ] **步骤 4：实现 ImageModule.vue**

`<script setup>` 顶部 import 增加 `Promotion` 图标：

```typescript
import { Download, Edit, Delete, Promotion } from '@element-plus/icons-vue'
```

批量操作栏（`batchDownload` 按钮之后）：

```html
              <el-button size="small" @click="batchSendToDevice">发送到设备</el-button>
```

右键菜单（`ctxDownload` 菜单项之后、`ctxRename` 之前）：

```html
        <div class="context-menu-item" @click="ctxSendToDevice">
          <el-icon><Promotion /></el-icon>
          <span>发送到设备</span>
        </div>
```

`<script setup>` 中 `batchDownload` 函数之后新增发送逻辑：

```typescript
async function sendImagesToDevices(ids: string[]) {
  if (ids.length === 0) return
  const deviceIds = [...deviceSelectedIds.value]
  if (deviceIds.length === 0) {
    ElMessage.warning('请先在设备面板中勾选设备')
    return
  }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('发送功能需要 pywebview 环境'); return }

  let targetDir = '/sdcard/AutoJS6/images'
  try {
    const { value } = await ElMessageBox.prompt(
      '输入设备端目标目录（绝对路径）：',
      '发送到设备',
      {
        inputValue: targetDir,
        inputPlaceholder: '/sdcard/AutoJS6/images',
        confirmButtonText: '发送',
        cancelButtonText: '取消',
      }
    )
    targetDir = value
  } catch {
    return // 用户取消
  }
  if (!targetDir.startsWith('/')) {
    ElMessage.warning('目录必须是绝对路径（以 / 开头）')
    return
  }

  const total = ids.length * deviceIds.length
  let successCount = 0
  for (const imgId of ids) {
    const results = await Promise.all(deviceIds.map(device_id =>
      api.send_image_to_device(device_id, imgId, targetDir)
    ))
    for (const r of results) {
      if (r.success) {
        successCount++
      } else {
        ElMessage.error(`设备 ${r.device_id.slice(0, 8)} 发送 ${imgId} 失败: ${r.error || '未知错误'}`)
      }
    }
  }
  if (successCount > 0) {
    ElMessage.success(`已发送 ${successCount}/${total} 张到设备`)
  }
}

async function batchSendToDevice() {
  await sendImagesToDevices([...selectedIds])
}

async function ctxSendToDevice() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()
  await sendImagesToDevices([row.id])
}
```

- [ ] **步骤 5：运行前端测试验证通过**

在 `frontend/` 目录运行：`npm test`
预期：PASS，全部用例通过（含既有用例）

- [ ] **步骤 6：前端类型检查 + 构建**

在 `frontend/` 目录运行：`npm run build`
预期：vue-tsc 无类型错误，vite build 产出 `../dist/` 正常

- [ ] **步骤 7：Commit（需 k 确认）**

```bash
git add frontend/src/pywebview.d.ts frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts
git commit -m "feat: 图片列表发送到设备入口（批量按钮 + 右键菜单）"
```

---

### 任务 6：部署文档更新

**文件：**
- 修改：`docs/device-deploy.md`

- [ ] **步骤 1：更新端点说明**

在 `docs/device-deploy.md`「快速使用」段落之后新增小节：

```markdown
## 设备端端点（autojs-server.js 9319 端口）

| 端点 | 方法 | 说明 |
|---|---|---|
| `/ping` | GET | 心跳与设备信息 |
| `/info` | GET | 扩展设备信息（电量、WiFi 等） |
| `/exec` | POST | 执行 AutoJS 代码 |
| `/screenshot` | GET | 全屏截图（JPEG 二进制） |
| `/find-image` | POST | 屏幕匹配模板图 |
| `/ocr` | POST | 文字识别（截图或指定图片） |
| `/upload?dir=<URL编码目录>&name=<URL编码文件名>` | POST | 上传图片到设备存储（body 为原始字节），同名自动重名 `xxx_1.png` |

`/upload` 用于「发送图片到设备」功能：PC 把图片库图片二进制直传保存到设备目录，设备端脚本可 `images.read(path)` 本地引用。旧版设备端无此端点，调用返回 404，需重新部署。
```

- [ ] **步骤 2：Commit（需 k 确认）**

```bash
git add docs/device-deploy.md
git commit -m "docs: 设备端端点表补充 /upload"
```

---

## 自检

**规格覆盖度对照：**

| 规格章节 | 对应任务 |
|---|---|
| 设备端 /upload 协议 + 连接处理重构 | 任务 4（readLine/readBodyBytes/handleUpload/handleConnection 重构） |
| 写入逻辑（mkdirs、自动重名、FileOutputStream、字节数校验） | 任务 4 步骤 2 |
| connection.py upload_file | 任务 1 |
| script_api.py send_image_to_device | 任务 2 |
| main.py _RootAPI 转发 | 任务 3 |
| pywebview.d.ts 签名 | 任务 5 步骤 1 |
| 前端入口（右键 + 批量）与交互流程 | 任务 5 步骤 4 |
| 测试（test_api / test_script_api / test_root_api） | 任务 1-3 |
| 部署文档 | 任务 6 |

**占位符扫描：** 无 TODO/待定；任务 2 测试中 `image_api_fixture_placeholder()` 已在步骤 1 末尾注明替换方式（该处为代码块内无法直接引用 fixture 的说明性写法，实现时按注记修正为 `image_api` 参数）。

**类型一致性：** `upload_file(target_dir, filename, data, timeout)` 签名在任务 1/2 一致；`send_image_to_device(device_id, img_id, target_dir, image_api, timeout)` 在任务 2/3 一致；前端 `send_image_to_device(device_id, img_id, target_dir)` 与 pywebview.d.ts 一致。

## 真机验收（实现完成后经 k 确认执行）

1. `python deploy_server.py --all` 部署新版 autojs-server.js（含 /upload）
2. 单张/多张图片发送到自定义目录（含中文目录名）
3. 同名文件自动重名（`xxx_1.png`）
4. 设备端脚本 `images.read(path)` 能读到发送的图片
5. 未勾选设备、设备离线、非法目录分别提示正确
