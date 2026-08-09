"""deploy_server.py — 部署设备端 autojs-server.js

原理：PC 起临时 HTTP 服务提供最新脚本文件，设备端通过 http.get 下载，
用 java.io.FileOutputStream 写入（字节精确），MD5 校验后优雅重启 server。

用法:
    python deploy_server.py 8t                # 按设备名部署（从设备库读取）
    python deploy_server.py --ip 240a:...     # 按设备 IP 部署（默认端口 9319）
    python deploy_server.py --all             # 部署到所有在线设备
    python deploy_server.py 1 8t --http-port 8080 --remote-path /sdcard/脚本/autojs-server.js

参数:
    设备名/--ip/--all     目标设备（互斥）
    --port               设备端 server 端口（默认 9319）
    --http-port          PC 临时 HTTP 服务端口（默认 8080）
    --remote-path        设备端脚本路径（默认 /sdcard/脚本/autojs-server.js）
    --script             要部署的本地文件（默认 autojs-server.js）
    --db                 设备库 SQLite 路径（默认 ~/.autojs-helper/devices.db）
"""

import argparse
import base64
import hashlib
import json
import math
import socket
import threading
import time
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

from app.connection import DeviceConnection
from app.store import DeviceStore

DEFAULT_HTTP_PORT = 8080
DEFAULT_REMOTE_PATH = "/sdcard/脚本/autojs-server.js"


# ---- 工具 ----

def compute_md5(path: str) -> str:
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


def all_local_ips() -> list[str]:
    """收集本机所有非回环 IPv4/IPv6 地址

    Windows 上 getaddrinfo(hostname) 只返回默认路由网卡、ipconfig 管道输出会被
    截断，均不可靠；用 PowerShell Get-NetIPAddress 枚举全部接口（IP 为纯 ASCII，
    不受控制台代码页影响）。非 Windows 平台回退 getaddrinfo。
    """
    import subprocess

    ips: set[str] = set()

    def keep(ip: str) -> bool:
        ip = ip.split("%")[0]  # 去掉 IPv6 zone id
        return not (
            ip.startswith("127.") or ip == "::1" or ip.startswith("fe80")
            or ip.startswith("169.254.")
        )

    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-NetIPAddress -AddressFamily IPv4,IPv6 | "
             "Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -ne '::1' "
             "-and $_.IPAddress -notlike '169.254.*' -and $_.IPAddress -notlike 'fe80*' } | "
             "Select-Object -ExpandProperty IPAddress"],
            capture_output=True, timeout=20,
        ).stdout
        for line in out.decode("gbk", errors="ignore").splitlines():
            ip = line.strip()
            if keep(ip):
                ips.add(ip)
    except Exception:
        pass

    if not ips:
        # 非 Windows 兜底
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None):
                if keep(info[4][0]):
                    ips.add(info[4][0])
        except OSError:
            pass

    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(ips)


def build_urls(device_ip: str, http_port: int, script_name: str) -> list[str]:
    """构建设备可尝试的下载地址列表（与设备同族的本机地址优先）"""
    v6 = ":" in device_ip
    family = socket.AF_INET6 if v6 else socket.AF_INET

    def fmt(ip: str) -> str:
        return f"[{ip}]" if ":" in ip else ip

    candidates = []
    for ip in all_local_ips():
        if (":" in ip) != v6:
            continue  # 只保留与设备地址同族的候选
        candidates.append(ip)

    # 用 UDP connect 探测对设备路由的接口，排最前
    routed = []
    for ip in candidates:
        try:
            s = socket.socket(family, socket.SOCK_DGRAM)
            s.bind((ip, 0))
            s.connect((device_ip, 80))
            s.close()
            routed.append(ip)
        except OSError:
            pass
    ordered = routed + [ip for ip in candidates if ip not in routed]
    return [f"http://{fmt(ip)}:{http_port}/{script_name}" for ip in ordered]


class _IPv6HTTPServer(HTTPServer):
    """IPv6 双栈 HTTP 服务器（Windows 下默认双栈，同时接受 IPv4）"""
    address_family = socket.AF_INET6


def start_http_server(port: int, directory: Path, file_name: str):
    """后台起 HTTP 服务提供脚本文件，返回停止函数

    优先 IPv6 双栈（覆盖 IPv4 与 IPv6 设备），失败回退 IPv4 only。
    """
    handler = type("DeployHandler", (BaseHTTPRequestHandler,), {
        "log_message": lambda self, *a: None,
        "do_GET": lambda self: _serve_file(self, directory, file_name),
    })

    server = None
    last_err = None
    try:
        server = _IPv6HTTPServer(("::", port), handler)
    except OSError as e:
        last_err = e
        try:
            server = HTTPServer(("0.0.0.0", port), handler)
        except OSError as e2:
            raise RuntimeError(f"HTTP 服务启动失败（端口 {port}）: {e2}") from e
    if server is None:
        raise RuntimeError(f"HTTP 服务启动失败（端口 {port}）: {last_err}")

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return lambda: server.shutdown()


def _serve_file(self: BaseHTTPRequestHandler, directory: Path, file_name: str):
    path = directory / file_name
    if not path.is_file():
        self.send_response(404)
        self.end_headers()
        return
    data = path.read_bytes()
    self.send_response(200)
    self.send_header("Content-Type", "application/javascript")
    self.send_header("Content-Length", str(len(data)))
    self.end_headers()
    self.wfile.write(data)


# ---- 设备端代码 ----

def build_deploy_js(urls: list[str], remote_path: str) -> str:
    """设备端：遍历候选 URL 下载 → FileOutputStream 写入 → 返回 MD5/字节数

    注意：此代码经 eval 执行，顶层不能有 return，用 IIFE 返回 JSON 字符串。
    不要用模板字符串转义引入任何 \r\n 之类的序列（会损坏写入的文件）。
    """
    urls_json = json.dumps(urls)
    path_json = json.dumps(remote_path)
    return f"""
(function () {{
    // 用 Java HttpURLConnection 下载：connectTimeout 精确可控，
    // AutoJS http.get 对不可达地址的挂起时间不可控，会拖垮整个部署
    function download(url) {{
        var u = new java.net.URL(url);
        var conn = u.openConnection();
        conn.setConnectTimeout(5000);
        conn.setReadTimeout(10000);
        conn.connect();
        var inS = conn.getInputStream();
        var bos = new java.io.ByteArrayOutputStream();
        var buf = java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE, 8192);
        var n;
        while ((n = inS.read(buf)) > 0) {{ bos.write(buf, 0, n); }}
        inS.close();
        return {{ code: conn.getResponseCode(), bytes: bos.toByteArray() }};
    }}
    var urls = {urls_json};
    var path = {path_json};
    var lastErr = "";
    for (var i = 0; i < urls.length; i++) {{
        try {{
            var r = download(urls[i]);
            if (r.code === 200) {{
                var fos = new java.io.FileOutputStream(path);
                fos.write(r.bytes);
                fos.close();
                var f = new java.io.File(path);
                var inS = new java.io.FileInputStream(f);
                var data = java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE, f.length());
                var off = 0;
                while (off < data.length) {{
                    var n = inS.read(data, off, data.length - off);
                    if (n < 0) break;
                    off += n;
                }}
                inS.close();
                var md = java.security.MessageDigest.getInstance("MD5");
                md.update(data);
                var digest = md.digest();
                var hex = "";
                for (var j = 0; j < digest.length; j++) {{
                    var b = digest[j] & 0xFF;
                    hex += (b < 16 ? "0" : "") + b.toString(16);
                }}
                return JSON.stringify({{ ok: true, bytes: r.bytes.length, md5: hex, url: urls[i] }});
            }}
            lastErr = "HTTP " + r.code;
        }} catch (e) {{
            lastErr = String(e);
        }}
    }}
    return JSON.stringify({{ ok: false, error: lastErr }});
}})()
"""


def build_restart_js(remote_path: str) -> str:
    """设备端：启动新引擎加载新脚本，随后触发旧引擎优雅退出

    新引擎端口绑定失败会自动重试（10 次 × 2 秒），旧引擎退出后接管。
    注意：本命令执行后旧引擎即将退出，响应可能丢失，调用方需容忍。
    """
    path_json = json.dumps(remote_path)
    return f"""
var e = engines.execScriptFile({path_json});
var id = e ? String(e.id) : "null";
java.lang.Thread.sleep(1500);
events.emit("exit");
"restart: new engine " + id
"""


# ---- 反向传输（设备→PC 不可达时用） ----

PUSH_CHUNK = 6000  # 每块 base64 字符数


def build_push_js(b64_chunk: str, remote_path: str, append: bool) -> str:
    """设备端：解码一块 base64 并写入（首块覆盖，后续追加）"""
    return f"""
(function () {{
    var b64 = {json.dumps(b64_chunk)};
    var bytes = java.util.Base64.getDecoder().decode(b64);
    var fos = new java.io.FileOutputStream({json.dumps(remote_path)}, {str(append).lower()});
    fos.write(bytes);
    fos.close();
    return JSON.stringify({{ ok: true, bytes: bytes.length }});
}})()
"""


def expected_decoded_len(b64_chunk: str) -> int:
    return math.floor(len(b64_chunk) * 3 / 4) - b64_chunk.count("=")


def deploy_push(conn: DeviceConnection, local_file: Path, remote_path: str,
                restart: bool = True) -> bool:
    """PC → 设备方向分块传输（依赖 /exec 通道，不依赖设备访问 PC）

    每块独立校验解码长度，失败自动重试该块。
    """
    b64 = base64.b64encode(local_file.read_bytes()).decode()
    total_blocks = math.ceil(len(b64) / PUSH_CHUNK)
    print(f"  [1/3] 反向传输（{total_blocks} 块 × {PUSH_CHUNK} 字符）...")
    for i in range(0, len(b64), PUSH_CHUNK):
        block = b64[i:i + PUSH_CHUNK]
        block_no = i // PUSH_CHUNK + 1
        expected = expected_decoded_len(block)
        for attempt in range(1, 4):
            try:
                resp = conn.exec_script(build_push_js(block, remote_path, i > 0), timeout=30)
                info = json.loads(resp["result"])
                if info.get("ok") and info["bytes"] == expected:
                    print(f"        块 {block_no}/{total_blocks}: {info['bytes']} 字节 [OK]")
                    break
                raise ValueError(f"块校验失败: 设备返回 {resp}")
            except Exception as e:
                if attempt == 3:
                    print(f"  [!] 块 {block_no} 传输失败: {e}")
                    return False
                time.sleep(1)

    print(f"  [2/3] 校验 MD5...")
    local_md5 = compute_md5(str(local_file))
    dev_md5 = query_device_md5(conn, remote_path)
    ok = dev_md5 == local_md5
    print(f"        MD5 校验: {'一致 [OK]' if ok else f'不一致 [FAIL]（设备 {dev_md5} vs 本地 {local_md5}）'}")
    if not ok:
        return False

    if not restart:
        print("  [3/3] 跳过重启（--no-restart）")
        return True
    return restart_server(conn, remote_path)


def query_device_md5(conn: DeviceConnection, remote_path: str) -> str:
    """设备端计算文件 MD5"""
    path_json = json.dumps(remote_path)
    js = f"""
(function () {{
    var f = new java.io.File({path_json});
    var inS = new java.io.FileInputStream(f);
    var data = java.lang.reflect.Array.newInstance(java.lang.Byte.TYPE, f.length());
    var off = 0;
    while (off < data.length) {{
        var n = inS.read(data, off, data.length - off);
        if (n < 0) break;
        off += n;
    }}
    inS.close();
    var md = java.security.MessageDigest.getInstance("MD5");
    md.update(data);
    var digest = md.digest();
    var hex = "";
    for (var j = 0; j < digest.length; j++) {{
        var b = digest[j] & 0xFF;
        hex += (b < 16 ? "0" : "") + b.toString(16);
    }}
    return hex;
}})()
"""
    resp = conn.exec_script(js, timeout=30)
    return resp.get("result", "")


def restart_server(conn: DeviceConnection, remote_path: str) -> bool:
    """重启设备端 server 并等待恢复"""
    print("  [3/3] 重启 server（新引擎接管端口）...")
    try:
        conn.exec_script(build_restart_js(remote_path), timeout=15)
    except Exception as e:
        print(f"        （重启命令响应丢失属预期: {e}）")
    for attempt in range(1, 6):
        time.sleep(3)
        try:
            check = conn.exec_script('"alive"', timeout=8)
            if check.get("result") == "alive":
                print(f"        server 已恢复 [OK]（等待 {attempt * 3} 秒）")
                return True
        except Exception:
            pass
    print("  [!] 等待 server 恢复超时（可能新引擎绑定失败，需检查设备）")
    return False


# ---- 部署流程 ----

def deploy_to_device(conn: DeviceConnection, local_file: Path, urls: list[str],
                     remote_path: str, restart: bool = True) -> bool:
    print(f"  [1/3] 下载并写入（{len(urls)} 个候选地址）...")
    try:
        resp = conn.exec_script(build_deploy_js(urls, remote_path), timeout=90)
    except Exception as e:
        print(f"  [!] 执行部署代码失败: {e}")
        return False
    if resp.get("status") != "success":
        print(f"  [!] 部署失败: {resp.get('message', resp)}")
        return False
    try:
        info = json.loads(resp["result"])
    except (KeyError, json.JSONDecodeError):
        print(f"  [!] 设备端返回异常: {resp}")
        return False
    if not info.get("ok"):
        print(f"  [!] 下载失败: {info.get('error')}")
        return False

    local_md5 = compute_md5(str(local_file))
    ok = info["md5"] == local_md5
    print(f"  [2/3] 写入 {info['bytes']} 字节（经 {info['url']}）")
    print(f"        MD5 校验: {'一致 [OK]' if ok else f'不一致 [FAIL]（设备 {info['md5']} vs 本地 {local_md5}）'}")
    if not ok:
        return False

    if not restart:
        print("  [3/3] 跳过重启（--no-restart）")
        return True
    return restart_server(conn, remote_path)


def resolve_devices(args, devices: dict) -> list[tuple[str, dict]]:
    """返回 [(名称, {ip, port})] 目标列表"""
    result = []
    if args.ip:
        result.append((args.ip, {"ip": args.ip, "port": args.port}))
        return result
    if args.all:
        for dev in devices.values():
            if dev.status == "online":
                result.append((dev.name, {"ip": dev.ip, "port": dev.port}))
        return result
    for name in args.devices:
        found = None
        for dev in devices.values():
            if dev.name == name:
                found = dev
                break
        if found:
            result.append((found.name, {"ip": found.ip, "port": found.port}))
        else:
            print(f"设备库中未找到 '{name}'，跳过（可用: {[d.name for d in devices.values()]}）")
    return result


def main():
    parser = argparse.ArgumentParser(description="部署设备端 autojs-server.js")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("devices", nargs="*", help="设备名（来自设备库）")
    group.add_argument("--ip", help="设备 IP（直接指定，不查设备库）")
    group.add_argument("--all", action="store_true", help="部署到所有在线设备")
    parser.add_argument("--port", type=int, default=9319, help="设备端端口（默认 9319）")
    parser.add_argument("--http-port", type=int, default=DEFAULT_HTTP_PORT, help="PC 临时 HTTP 端口（默认 8080）")
    parser.add_argument("--remote-path", default=DEFAULT_REMOTE_PATH, help="设备端脚本路径")
    parser.add_argument("--script", default="autojs-server.js", help="本地脚本文件名（默认 autojs-server.js）")
    parser.add_argument("--db", default=None, help="设备库路径（默认 ~/.autojs-helper/devices.db）")
    parser.add_argument("--no-restart", action="store_true", help="只更新文件，不重启 server")
    parser.add_argument("--push", action="store_true",
                        help="强制反向传输模式（PC→设备分块传 base64，设备无法访问 PC 时用）")
    args = parser.parse_args()

    if not args.devices and not args.ip and not args.all:
        parser.error("请指定设备名、--ip 或 --all")

    project_dir = Path(__file__).resolve().parent
    local_file = project_dir / args.script
    if not local_file.is_file():
        print(f"本地脚本不存在: {local_file}")
        return 1

    db_path = args.db or str(Path.home() / ".autojs-helper" / "devices.db")
    devices = {}
    if Path(db_path).is_file():
        devices = DeviceStore(db_path).load_all()

    targets = resolve_devices(args, devices)
    if not targets:
        print("没有可部署的目标设备")
        return 1

    # 起临时 HTTP 服务
    stop_server = start_http_server(args.http_port, project_dir, local_file.name)
    print(f"临时 HTTP 服务已启动（端口 {args.http_port}），部署 {local_file.name} 到 {len(targets)} 台设备")

    results = {}
    for name, target in targets:
        print(f"\n=== 部署到 {name} ({target['ip']}:{target['port']}) ===")
        urls = build_urls(target["ip"], args.http_port, local_file.name)
        if not urls:
            print("  [!] 无法确定本机对设备的可达地址，检查网络")
            results[name] = False
            continue
        try:
            conn = DeviceConnection(target["ip"], target["port"], timeout=8.0)
            conn.connect()
        except Exception as e:
            print(f"  [!] 连接设备失败: {e}")
            results[name] = False
            continue
        if args.push:
            print("  （--push：强制反向传输模式）")
            results[name] = deploy_push(conn, local_file, args.remote_path,
                                        restart=not args.no_restart)
        else:
            results[name] = deploy_to_device(conn, local_file, urls,
                                             args.remote_path, restart=not args.no_restart)
            if not results[name]:
                print("  [!] HTTP 下载失败，回退反向传输模式...")
                results[name] = deploy_push(conn, local_file, args.remote_path,
                                            restart=not args.no_restart)

    stop_server()
    print("\n=== 部署结果 ===")
    ok_count = sum(1 for v in results.values() if v)
    for name, ok in results.items():
        print(f"  {name}: {'成功 [OK]' if ok else '失败 [FAIL]'}")
    print(f"{ok_count}/{len(results)} 成功")
    return 0 if ok_count == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
