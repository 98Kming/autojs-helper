/**
 * autojs-helper 设备端 HTTP 服务 demo
 *
 * 用途：验证 Java ServerSocket 在 AutoJS6 / AutoX.js 上的可行性
 * 用法：在 AutoJS App 中加载运行此脚本，然后在 PC 端运行 test-connection.py
 */

importClass(java.net.ServerSocket);
importClass(java.net.Socket);
importClass(java.net.InetSocketAddress);
importClass(java.io.InputStream);
importClass(java.io.OutputStream);
importClass(java.io.BufferedReader);
importClass(java.io.InputStreamReader);
importClass(java.io.PrintWriter);
importClass(java.lang.System);
importClass(java.lang.Thread);

const PORT = 9319;
const TAG = "[AutoJS-Server]";

// ---- 工具 ----

/** 从 InputStream 读取 HTTP 请求的第一行（请求行） */
function readRequestLine(inputStream) {
    let reader = new BufferedReader(new InputStreamReader(inputStream, "UTF-8"));
    return reader.readLine();
}

/** 读取所有请求头（读到空行为止） */
function readHeaders(reader) {
    let headers = {};
    let line;
    // Rhino 中 Java String 的 length 是属性不是方法，用 line.length 而不是 line.length()
    while ((line = reader.readLine()) !== null && line.length > 0) {
        let colon = line.indexOf(":");
        if (colon > 0) {
            headers[line.substring(0, colon).trim().toLowerCase()] =
                line.substring(colon + 1).trim();
        }
    }
    return headers;
}

/** 读取请求体 */
function readBody(reader, contentLength) {
    if (!contentLength || contentLength <= 0) return "";
    let chars = java.lang.reflect.Array.newInstance(java.lang.Character.TYPE, contentLength);
    reader.read(chars, 0, contentLength);
    return new java.lang.String(chars);
}

/** 发送 HTTP 响应 */
function sendResponse(outputStream, statusCode, statusText, contentType, body) {
    let bodyBytes = new java.lang.String(body).getBytes("UTF-8");
    let response =
        "HTTP/1.1 " + statusCode + " " + statusText + "\r\n" +
        "Content-Type: " + contentType + "; charset=utf-8\r\n" +
        "Content-Length: " + bodyBytes.length + "\r\n" +
        "Access-Control-Allow-Origin: *\r\n" +
        "Connection: close\r\n" +
        "\r\n";
    outputStream.write(new java.lang.String(response).getBytes("UTF-8"));
    outputStream.write(bodyBytes);
    outputStream.flush();
}

/** 发送 JSON 响应 */
function sendJson(outputStream, statusCode, data) {
    sendResponse(outputStream, statusCode, "OK", "application/json", JSON.stringify(data));
}

/** 发送 CORS 预检响应 */
function sendCors(outputStream) {
    let response =
        "HTTP/1.1 204 No Content\r\n" +
        "Access-Control-Allow-Origin: *\r\n" +
        "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n" +
        "Access-Control-Allow-Headers: Content-Type\r\n" +
        "Connection: close\r\n" +
        "\r\n";
    outputStream.write(new java.lang.String(response).getBytes("UTF-8"));
    outputStream.flush();
}

// ---- 业务处理 ----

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
    let resp = {
        status: "ok",
        device: getDeviceInfo()
    };
    sendJson(outputStream, 200, resp);
}

function handleInfo(outputStream) {
    let info = getDeviceInfo();
    // 额外信息
    info.battery = device.getBattery ? device.getBattery() : -1;
    info.wifiEnabled = device.isWifiEnabled ? device.isWifiEnabled() : false;
    let resp = { status: "ok", device: info };
    sendJson(outputStream, 200, resp);
}

function handleExec(outputStream, body) {
    try {
        let data = JSON.parse(body);
        let script = data.script || "";
        if (!script) {
            sendJson(outputStream, 400, { status: "error", message: "缺少 script 参数" });
            return;
        }
        // 执行脚本（同步，简单的 eval）
        let result = eval(script);
        sendJson(outputStream, 200, { status: "success", result: String(result) });
    } catch (e) {
        sendJson(outputStream, 500, { status: "error", message: e.message || String(e) });
    }
}

function handle404(outputStream, path) {
    sendJson(outputStream, 404, { status: "error", message: "端点不存在: " + path });
}

// ---- 路由 ----

function route(method, path, outputStream, body) {
    log(TAG + " " + method + " " + path);
    if (path === "/ping" && method === "GET") {
        handlePing(outputStream);
    } else if (path === "/info" && method === "GET") {
        handleInfo(outputStream);
    } else if (path === "/exec" && method === "POST") {
        handleExec(outputStream, body);
    } else {
        handle404(outputStream, path);
    }
}

// ---- 连接处理（每个连接在独立线程中执行） ----

function handleConnection(socket) {
    let inputStream = null;
    let outputStream = null;
    try {
        inputStream = socket.getInputStream();
        outputStream = socket.getOutputStream();

        let reader = new BufferedReader(new InputStreamReader(inputStream, "UTF-8"));
        let requestLine = reader.readLine();

        if (!requestLine) {
            socket.close();
            return;
        }

        // 解析请求行: "GET /ping HTTP/1.1"
        let parts = requestLine.split(" ");
        if (parts.length < 2) {
            socket.close();
            return;
        }
        let method = parts[0].toUpperCase();
        let path = parts[1];

        // 读请求头
        let headers = readHeaders(reader);
        let contentLength = parseInt(headers["content-length"] || "0");
        let body = readBody(reader, contentLength);

        // CORS 预检
        if (method === "OPTIONS") {
            sendCors(outputStream);
            socket.close();
            return;
        }

        // 路由分发
        route(method, path, outputStream, body);
    } catch (e) {
        log(TAG + " 处理请求出错: " + e);
    } finally {
        try { if (outputStream) outputStream.close(); } catch (e) {}
        try { if (inputStream) inputStream.close(); } catch (e) {}
        try { socket.close(); } catch (e) {}
    }
}

// ---- 主循环 ----

log(TAG + " 启动... 端口: " + PORT);
toast("HTTP 服务启动: " + PORT);

let server = null;
let running = true;

// 脚本停止时安全释放端口——不在这里 close server
// 改为由主循环通过 setSoTimeout 定期醒来检查 running 标志，
// 由 finally 块统一关闭，避免跨线程竞态条件导致端口泄漏
events.on("exit", function() {
    log(TAG + " 退出信号已收到，通知主循环停止");
    running = false;
    device.cancelKeepingAwake();
});

try {
    // 必须先 setReuseAddress(true) 再 bind，否则 SO_REUSEADDR 不生效
    server = new ServerSocket();
    server.setReuseAddress(true);
    server.bind(new InetSocketAddress(PORT));
    // accept() 每 1 秒超时一次，让主循环有机会检查 running 标志
    server.setSoTimeout(1000);
    // 保持屏幕常亮，防止 Android 杀进程
    device.keepScreenOn(3600 * 1000);

    while (running) {
        try {
            let client = server.accept();
            // 每个连接用独立线程处理（并发支持）
            threads.start(function() {
                handleConnection(client);
            });
        } catch (e) {
            // setSoTimeout 导致的超时异常，属于正常唤醒
            // 继续循环检查 running 状态
        }
    }

    log(TAG + " 主循环已退出，正在释放端口...");
} catch (e) {
    log(TAG + " 服务异常: " + e);
    toast("服务异常停止: " + e.message);
} finally {
    if (server) {
        try { server.close(); } catch (e) {}
    }
    device.cancelKeepingAwake();
}
