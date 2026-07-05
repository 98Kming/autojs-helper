/**
 * autojs-helper 设备端 HTTP 服务 — 最小可行性验证 demo
 *
 * 用途：验证 Java ServerSocket 在 AutoJS6 / AutoX.js 上的可行性和端口释放机制。
 * 完整实现见 autojs-server.js（含 /info、/exec 等端点）。
 *
 * 用法：在 AutoJS App 中加载运行此脚本，PC 端运行 test-connection.py
 * 端口：9319
 * 端点：GET /ping（其余返回 404）
 */

importClass(java.net.ServerSocket);
importClass(java.net.Socket);
importClass(java.net.InetSocketAddress);
importClass(java.io.InputStreamReader);
importClass(java.io.BufferedReader);
importClass(java.util.concurrent.Executors);
importClass(java.lang.Runnable);

const PORT = 9319;
const TAG = "[AutoJS-Demo]";
const threadPool = Executors.newCachedThreadPool();

// ---- 工具 ----

/** 读取请求头 */
function readHeaders(reader) {
    let headers = {};
    let line;
    while ((line = reader.readLine()) !== null && line.length > 0) {
        let colon = line.indexOf(":");
        if (colon > 0) {
            headers[line.substring(0, colon).trim().toLowerCase()] =
                line.substring(colon + 1).trim();
        }
    }
    return headers;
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

function sendJson(outputStream, statusCode, data) {
    sendResponse(outputStream, statusCode, "OK", "application/json", JSON.stringify(data));
}

// ---- 连接处理 ----

function handleConnection(socket) {
    let inputStream = null;
    let outputStream = null;
    try {
        socket.setSoTimeout(10000); // 读超时 10 秒
        inputStream = socket.getInputStream();
        outputStream = socket.getOutputStream();

        let reader = new BufferedReader(new InputStreamReader(inputStream, "UTF-8"));
        let requestLine = reader.readLine();
        if (!requestLine) { socket.close(); return; }

        let parts = requestLine.split(" ");
        if (parts.length < 2) { socket.close(); return; }

        let method = parts[0].toUpperCase();
        let path = parts[1];
        let headers = readHeaders(reader);

        // 仅支持 GET /ping
        if (path === "/ping" && method === "GET") {
            sendJson(outputStream, 200, { status: "ok" });
        } else if (method === "OPTIONS") {
            let h =
                "HTTP/1.1 204 No Content\r\n" +
                "Access-Control-Allow-Origin: *\r\n" +
                "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n" +
                "Access-Control-Allow-Headers: Content-Type\r\n" +
                "Connection: close\r\n" +
                "\r\n";
            outputStream.write(new java.lang.String(h).getBytes("UTF-8"));
            outputStream.flush();
        } else {
            sendJson(outputStream, 404, { status: "error", message: "端点不存在: " + path });
        }
    } catch (e) {
        log(TAG + " 请求处理异常: " + e);
    } finally {
        try { if (outputStream) outputStream.close(); } catch (e) {}
        try { if (inputStream) inputStream.close(); } catch (e) {}
        try { socket.close(); } catch (e) {}
    }
}

// ---- 主循环 ----

log(TAG + " 启动 demo 服务，端口: " + PORT);
try { toast("AutoJS demo 已启动 :" + PORT); } catch (e) {}

let server = null;
let running = true;

events.on("exit", function () {
    log(TAG + " 退出信号已收到");
    running = false;
    try { device.cancelKeepingAwake(); } catch (e) {}
    try { threadPool.shutdownNow(); } catch (e) {}
});

try {
    server = new ServerSocket();
    server.setReuseAddress(true);
    server.bind(new InetSocketAddress(PORT));
    server.setSoTimeout(1000);
    try { device.keepScreenOn(3600 * 1000); } catch (e) {}

    while (running) {
        try {
            let client = server.accept();
            threadPool.execute(new Runnable(function () {
                handleConnection(client);
            }));
        } catch (e) {
            if (String(e).indexOf("SocketTimeout") < 0) {
                log(TAG + " accept 异常: " + e);
            }
        }
    }
} catch (e) {
    log(TAG + " 服务异常: " + e);
    try { toast("服务异常停止: " + e.message); } catch (ee) {}
} finally {
    if (server) { try { server.close(); } catch (e) {} }
    try { device.cancelKeepingAwake(); } catch (e) {}
}
