/**
 * autojs-helper 设备端 HTTP 服务
 *
 * 运行在 AutoJS6 / AutoX.js 上，基于 Java ServerSocket 手动实现 HTTP 协议。
 * 配合 PC 端 autojs-helper 桌面工具使用。
 *
 * 用法：在 AutoJS App 中加载并运行此脚本即可。
 * 端口：9319
 * 端点：GET /ping | GET /info | POST /exec | GET /screenshot | POST /find-image | POST /ocr | POST /upload
 *
 * /exec 根据 eval 返回值类型自动选择响应格式：
 *   - byte[] → 直接返回二进制（Content-Type: application/octet-stream）
 *   - 其他   → JSON 封装 {"status":"success","result":"..."}
 */

importClass(java.net.ServerSocket);
importClass(java.net.Socket);
importClass(java.net.InetSocketAddress);
importClass(java.net.InetAddress);
importClass(java.io.InputStream);
importClass(java.io.OutputStream);
importClass(java.lang.System);
importClass(java.util.concurrent.Executors);
importClass(java.lang.Runnable);

var PORT = 9319;
var TAG = "[autojs-helper]";

var threadPool = Executors.newCachedThreadPool();

// ---- HTTP 工具 -----------------------------------------------------------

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
    // "" + 强制转 JS 字符串：Java String 的 .length 在 Rhino 中是函数而非数字，
    // 直接返回 Java String 会导致调用方 line.length > 0 判断恒为 false
    return "" + new java.lang.String(arr, "UTF-8");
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

/** 发送文本响应 */
function sendTextResponse(outputStream, statusCode, statusText, contentType, bodyStr) {
    var bodyBytes = new java.lang.String(bodyStr).getBytes("UTF-8");
    var header =
        "HTTP/1.1 " + statusCode + " " + statusText + "\r\n" +
        "Content-Type: " + contentType + "; charset=utf-8\r\n" +
        "Content-Length: " + bodyBytes.length + "\r\n" +
        "Access-Control-Allow-Origin: *\r\n" +
        "Connection: close\r\n" +
        "\r\n";
    outputStream.write(new java.lang.String(header).getBytes("UTF-8"));
    outputStream.write(bodyBytes);
    outputStream.flush();
}

/** 发送二进制响应 */
function sendBinaryResponse(outputStream, statusCode, statusText, contentType, bytes) {
    var header =
        "HTTP/1.1 " + statusCode + " " + statusText + "\r\n" +
        "Content-Type: " + contentType + "\r\n" +
        "Content-Length: " + bytes.length + "\r\n" +
        "Access-Control-Allow-Origin: *\r\n" +
        "Connection: close\r\n" +
        "\r\n";
    outputStream.write(new java.lang.String(header).getBytes("UTF-8"));
    outputStream.write(bytes);
    outputStream.flush();
}

function sendJson(outputStream, statusCode, data) {
    sendTextResponse(outputStream, statusCode, "OK", "application/json", JSON.stringify(data));
}

function sendCors(outputStream) {
    var header =
        "HTTP/1.1 204 No Content\r\n" +
        "Access-Control-Allow-Origin: *\r\n" +
        "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n" +
        "Access-Control-Allow-Headers: Content-Type\r\n" +
        "Connection: close\r\n" +
        "\r\n";
    outputStream.write(new java.lang.String(header).getBytes("UTF-8"));
    outputStream.flush();
}

/** 判断是否为 byte 数组 */
function isByteArray(obj) {
    try {
        var cls = obj.getClass();
        return cls.isArray() && cls.getComponentType().getName() === "byte";
    } catch (e) {
        return false;
    }
}

// ---- 业务处理 -------------------------------------------------------------

function getDeviceInfo() {
    return {
        model: device.model || "Unknown",
        brand: device.brand || "Unknown",
        androidVersion: device.release || "Unknown",
        sdkInt: device.sdkInt || 0,
        resolution: device.width + "x" + device.height,
        screenWidth: device.width,
        screenHeight: device.height,
        autojsVersion: app.versionName || "Unknown",
        uptime: Math.floor(System.currentTimeMillis() / 1000)
    };
}

function handlePing(outputStream) {
    sendJson(outputStream, 200, { status: "ok", device: getDeviceInfo() });
}

function handleInfo(outputStream) {
    var info = getDeviceInfo();
    info.battery = device.getBattery ? device.getBattery() : -1;
    info.wifiEnabled = device.isWifiEnabled ? device.isWifiEnabled() : false;
    sendJson(outputStream, 200, { status: "ok", device: info });
}

function handleExec(outputStream, body, headers) {
    try {
        // 校验 Content-Type 必须包含 json
        var ct = (headers && headers["content-type"]) || "";
        if (ct.length > 0 && ct.indexOf("json") < 0) {
            sendJson(outputStream, 415, { status: "error", message: "Content-Type 必须为 application/json" });
            return;
        }
        var data = JSON.parse(body);
        var script = data.script || "";
        if (!script) {
            sendJson(outputStream, 400, { status: "error", message: "缺少 script 参数" });
            return;
        }
        var result = eval(script);

        // 根据返回值类型选择响应格式
        if (isByteArray(result)) {
            sendBinaryResponse(outputStream, 200, "OK", "application/octet-stream", result);
        } else {
            sendJson(outputStream, 200, { status: "success", result: String(result) });
        }
    } catch (e) {
        sendJson(outputStream, 500, { status: "error", message: e.message || String(e) });
    }
}

function handleScreenshot(outputStream) {
    try {
        var img
        try {
            img = captureScreen();
        } catch (e) {
           if(!images.requestScreenCapture()) {
               sendJson(outputStream, 500, { status: "error", message: "截图失败：请检查截图权限" });
               return;
           }
           img = captureScreen();
        }
        var bytes = images.toBytes(img, "jpg", 85);
        img.recycle();
        sendBinaryResponse(outputStream, 200, "OK", "image/jpeg", bytes);
    } catch (e) {
        sendJson(outputStream, 500, { status: "error", message: e.message || String(e) });
    }
}

function handleFindImage(outputStream, body) {
    try {
        var params = JSON.parse(body);
        if (!params.image) {
            sendJson(outputStream, 400, { success: false, error: "缺少 image 字段" });
            return;
        }
        var template = images.fromBase64(params.image);
        if (!template) {
            sendJson(outputStream, 400, { success: false, error: "模板图片解码失败" });
            return;
        }
        var screen
        try {
            screen = captureScreen();
        } catch (e) {
            if (!images.requestScreenCapture()) {
                template.recycle();
                sendJson(outputStream, 500, { success: false, error: "截图失败：请检查截图权限" });
                return;
            }
            screen = captureScreen();
        }
        if (!screen) {
            template.recycle();
            sendJson(outputStream, 500, { success: false, error: "截图失败" });
            return;
        }
        var threshold = params.threshold || 0.7;
        // 缩放：只允许 0 < scale <= 1（只缩不放），无效值按 1.0（不缩放）处理
        var scale = params.scale || 1.0;
        if (scale <= 0 || scale > 1) scale = 1.0;
        var scaleTarget = params.scaleTarget || "template";

        var restoreCoords = false;
        if (scaleTarget === "screen" && scale < 1.0) {
            var scaledScreen = images.scale(screen, scale, scale);
            screen.recycle();
            screen = scaledScreen;
            restoreCoords = true;
        } else if (scaleTarget === "template" && scale < 1.0) {
            var scaledTemplate = images.scale(template, scale, scale);
            template.recycle();
            template = scaledTemplate;
        }

        var options = { threshold: threshold };
        if (params.region) {
            // 缩放截图时 region 同步缩放，否则搜索区域在缩小后的截图上错位
            if (restoreCoords) {
                options.region = [
                    Math.round(params.region.x * scale),
                    Math.round(params.region.y * scale),
                    Math.max(1, Math.round(params.region.w * scale)),
                    Math.max(1, Math.round(params.region.h * scale))
                ];
            } else {
                options.region = [params.region.x, params.region.y, params.region.w, params.region.h];
            }
        }
        var result = images.matchTemplate(screen, template, options);
        screen.recycle();
        template.recycle();

        var matches = [];
        if (result && result.matches) {
            for (var i = 0; i < result.matches.length; i++) {
                var px = result.matches[i].point.x;
                var py = result.matches[i].point.y;
                matches.push({
                    // 缩放截图时坐标还原到真实屏幕坐标
                    x: restoreCoords ? Math.round(px / scale) : px,
                    y: restoreCoords ? Math.round(py / scale) : py,
                    similarity: result.matches[i].similarity,
                });
            }
        }
        sendJson(outputStream, 200, {
            success: true,
            matches: matches,
            matchCount: matches.length,
        });
    } catch (e) {
        sendJson(outputStream, 500, { success: false, error: e.message || String(e) });
    }
}

function handleOcr(outputStream, body) {
    try {
        var params = JSON.parse(body);
        var region = params.region || null;
        var imageB64 = params.image || null;

        var img;
        var isScreen = false;
        if (imageB64) {
            // 图片识别模式：识别 PC 端传入的图片，不截屏
            img = images.fromBase64(imageB64);
            if (!img) {
                sendJson(outputStream, 500, { success: false, texts: [], error: "图片解码失败" });
                return;
            }
        } else {
            isScreen = true;
            try {
                img = captureScreen();
            } catch (e) {
                if (!images.requestScreenCapture()) {
                    sendJson(outputStream, 500, { success: false, texts: [], error: "截图失败：请检查截图权限" });
                    return;
                }
                img = captureScreen();
            }
            if (!img) {
                sendJson(outputStream, 500, { success: false, texts: [], error: "截图失败" });
                return;
            }
        }

        var rx = region ? region.x : 0;
        var ry = region ? region.y : 0;
        var rw = region ? region.w : img.getWidth();
        var rh = region ? region.h : img.getHeight();

        var texts = [];
        var got = false;
        var clip = null;

        // 三路降级：gmlkit → gml → AutoJS6 ocr
        if (!got && typeof gmlkit !== 'undefined') {
            try {
                clip = images.clip(img, rx, ry, rw, rh);
                if (clip) {
                    var root = gmlkit.ocr(clip, 'zh');
                    var kids = root && root.children;
                    if (kids && kids.length > 0) {
                        for (var i = 0; i < kids.length; i++) {
                            var k = kids[i];
                            var b = k.bounds;
                            // children bounds 是相对裁剪图的坐标，加回偏移得到屏幕绝对坐标
                            texts.push({
                                text: k.text || "",
                                confidence: (typeof k.confidence === 'number' && k.confidence >= 0) ? k.confidence : null,
                                bounds: b ? { left: b.left + rx, top: b.top + ry, right: b.right + rx, bottom: b.bottom + ry } : null
                            });
                        }
                    } else if (root && root.text) {
                        texts.push({ text: root.text, confidence: null, bounds: null });
                    }
                    got = texts.length > 0;
                }
            } catch (e) {
                got = false;
            }
            if (clip) { try { clip.recycle(); } catch (e) {} }
            clip = null;
        }

        if (!got && typeof gml !== 'undefined') {
            try {
                var arr = gml.ocr(img, [rx, ry, rw, rh]);
                if (arr && arr.length > 0) {
                    var first = arr[0];
                    var txt = (first && first.text) ? first.text : String(first || "");
                    if (txt) {
                        texts.push({ text: txt, confidence: null, bounds: null });
                        got = true;
                    }
                }
            } catch (e) {
                got = false;
            }
        }

        if (!got && typeof ocr !== 'undefined') {
            try {
                var opts = region ? { region: [rx, ry, rw, rh] } : undefined;
                var results = ocr.recognizeText(img, opts);
                for (var i = 0; i < results.length; i++) {
                    var it = results[i];
                    var b2 = it.bounds;
                    texts.push({
                        text: it.text || "",
                        confidence: (typeof it.confidence === 'number') ? it.confidence : null,
                        bounds: b2 ? { left: b2.left, top: b2.top, right: b2.right, bottom: b2.bottom } : null
                    });
                }
                got = texts.length > 0;
            } catch (e) {
                got = false;
            }
        }

        // 截屏模式返回识别所用截图；图片模式前端已有原图，无需返回
        if (isScreen) {
            var jpgBytes = images.toBytes(img, "jpg", 85);
            var b64 = java.util.Base64.getEncoder().encodeToString(jpgBytes);
            var iw = img.getWidth();
            var ih = img.getHeight();
            img.recycle();
            sendJson(outputStream, 200, {
                success: true,
                texts: texts,
                image_base64: b64,
                image_width: iw,
                image_height: ih,
                error: null
            });
        } else {
            img.recycle();
            sendJson(outputStream, 200, {
                success: true,
                texts: texts,
                image_base64: null,
                image_width: null,
                image_height: null,
                error: null
            });
        }
    } catch (e) {
        sendJson(outputStream, 500, { success: false, texts: [], error: e.message || String(e) });
    }
}

function handleUpload(outputStream, query, inputStream, contentLength) {
    try {
        if (!contentLength || contentLength <= 0) {
            sendJson(outputStream, 400, { success: false, error: "内容为空" });
            return;
        }
        var params = {};
        if (query) {
            var pairs = query.split("&");
            for (var i = 0; i < pairs.length; i++) {
                var kv = pairs[i].split("=", 2);
                if (kv.length === 2) {
                    try {
                        params[decodeURIComponent(kv[0])] = decodeURIComponent(kv[1]);
                    } catch (e) {
                        sendJson(outputStream, 400, { success: false, error: "非法 URL 编码" });
                        return;
                    }
                }
            }
        }
        var dir = params.dir || "";
        var name = params.name || "";
        log(TAG + " upload " + name + " -> " + dir + " size=" + contentLength);
        if (!dir || dir.charAt(0) !== "/") {
            sendJson(outputStream, 400, { success: false, error: "dir 必须为绝对路径" });
            return;
        }
        if (!name || name.indexOf("/") >= 0 || name.indexOf("..") >= 0) {
            sendJson(outputStream, 400, { success: false, error: "非法文件名" });
            return;
        }
        // 覆盖模式：值为 1/true 视为真，直接覆盖同名文件
        var overwrite = params.overwrite === "1" || params.overwrite === "true";
        dir = dir.replace(/\/+$/, "");

        var dirFile = new java.io.File(dir);
        if (!dirFile.exists() && !dirFile.mkdirs()) {
            sendJson(outputStream, 500, { success: false, error: "创建目录失败: " + dir });
            return;
        }

        // 覆盖模式：写临时文件成功后 rename 替换；直接 FileOutputStream 打开同名文件会立即截断，
        // 中途失败（socket 超时等）原文件已损坏，tmp + rename 保证失败时原文件完好
        if (overwrite) {
            var tmp = new java.io.File(dirFile, name + ".tmp." + new Date().getTime() + Math.floor(Math.random() * 10000));
            var fos = new java.io.FileOutputStream(tmp);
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
                tmp.delete();
                sendJson(outputStream, 500, { success: false, error: "上传不完整: " + written + "/" + contentLength });
                return;
            }
            if (!tmp.renameTo(new java.io.File(dirFile, name))) {
                tmp.delete();
                sendJson(outputStream, 500, { success: false, error: "覆盖目标文件失败: " + name });
                return;
            }
            sendJson(outputStream, 200, { success: true, path: dir + "/" + name });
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
        // 上传中途异常（如 socket 超时）时清理已创建的目标文件/临时文件，避免残留
        try { if (target) target.delete(); } catch (e2) {}
        try { if (tmp) tmp.delete(); } catch (e3) {}
        sendJson(outputStream, 500, { success: false, error: e.message || String(e) });
    }
}

function handle404(outputStream, path) {
    sendJson(outputStream, 404, { status: "error", message: "端点不存在: " + path });
}

// ---- 路由 -----------------------------------------------------------------

function route(method, path, outputStream, body, headers) {
    log(TAG + " " + method + " " + path);
    if (method === "OPTIONS") {
        sendCors(outputStream);
    } else if (path === "/ping" && method === "GET") {
        handlePing(outputStream);
    } else if (path === "/info" && method === "GET") {
        handleInfo(outputStream);
    } else if (path === "/exec" && method === "POST") {
        handleExec(outputStream, body, headers);
    } else if (path === "/screenshot" && method === "GET") {
        handleScreenshot(outputStream);
    } else if (path === "/find-image" && method === "POST") {
        handleFindImage(outputStream, body);
    } else if (path === "/ocr" && method === "POST") {
        handleOcr(outputStream, body);
    } else {
        handle404(outputStream, path);
    }
}

// ---- 连接处理 -------------------------------------------------------------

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
            var body = bodyBytes ? "" + new java.lang.String(bodyBytes, "UTF-8") : "";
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

// ---- 主循环 ---------------------------------------------------------------

log(TAG + " 启动 HTTP 服务，端口: " + PORT);
try { toast("autojs-helper 已启动 :" + PORT); } catch (e) {}

var server = null;
var running = true;

events.on("exit", function () {
    log(TAG + " 退出信号已收到，通知主循环停止");
    running = false;
    device.cancelKeepingAwake();
    try { threadPool.shutdownNow(); } catch (e) {}
});

try {
    // 必须先 setReuseAddress(true) 再 bind，否则 SO_REUSEADDR 不生效
    // bind 失败（端口被旧实例占用/TIME_WAIT）时自动重试，等待端口释放
    var bindOk = false;
    for (var i = 0; i < 10 && !bindOk; i++) {
        try {
            // 优先绑定 IPv6 通配地址（Android 默认 v6only=0，双栈同时接受 IPv4/IPv6 连接）。
            // 移动网络设备常只有公网 IPv6，IPv4-only 绑定时 IPv6 SYN 会被内核 RST（WinError 10054）。
            // 少数系统 bindv6only=1 或禁 IPv6 时回退 IPv4 绑定。
            server = new ServerSocket();
            server.setReuseAddress(true);
            try {
                server.bind(new InetSocketAddress(InetAddress.getByName("::"), PORT));
            } catch (e) {
                server = new ServerSocket();
                server.setReuseAddress(true);
                server.bind(new InetSocketAddress(PORT));
            }
            bindOk = true;
        } catch (e) {
            if (i < 9) { java.lang.Thread.sleep(2000); }
        }
    }
    if (!bindOk) {
        throw new java.lang.Exception("端口 " + PORT + " 绑定失败（重试 10 次后仍被占用）");
    }
    // accept() 每 1 秒超时一次，让主循环有机会检查 running 标志
    // 这样就不用依赖 exit 回调跨线程关闭 socket，避免了竞态条件
    server.setSoTimeout(1000);
    device.keepScreenOn(3600 * 1000);

    while (running) {
        try {
            let client = server.accept();
            threadPool.execute(new Runnable(function () {
                handleConnection(client);
            }));
        } catch (e) {
            // 预期内：setSoTimeout 每 1 秒超时一次，用于检查 running 状态
            // 非超时异常记录日志，避免静默吞掉意外错误
            if (String(e).indexOf("SocketTimeout") < 0) {
                log(TAG + " accept 异常: " + e);
            }
        }
    }

    log(TAG + " 主循环已退出，正在释放端口 " + PORT);
} catch (e) {
    log(TAG + " 服务异常: " + e);
    try { toast("服务异常停止: " + e.message); } catch (ee) {}
} finally {
    if (server) { try { server.close(); } catch (e) {} }
    device.cancelKeepingAwake();
}
