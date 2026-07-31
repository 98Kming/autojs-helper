"""验证 AutoJS HTTP 服务端连接可行性

用法：
    1. 在 Android 设备上打开 AutoJS/AutoX.js，加载并运行 demo/autojs-server-demo.js
    2. 确认手机和 PC 在同一局域网
    3. 运行本脚本，替换 DEVICE_IP 为设备实际 IP

    python demo/test-connection.py
"""

import json
import sys
import time
import urllib.request
import urllib.error

DEVICE_IP = "192.168.43.231"  # ← 改为你的设备 IP(IPv6 地址会被自动加方括号)
DEVICE_PORT = 9319
DEVICE_HOST = f"[{DEVICE_IP}]" if ":" in DEVICE_IP else DEVICE_IP
BASE_URL = f"http://{DEVICE_HOST}:{DEVICE_PORT}"


def http_get(path, timeout=5):
    """发送 GET 请求，返回 (status_code, body_dict)"""
    url = f"{BASE_URL}{path}"
    start = time.monotonic()
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            latency_ms = int((time.monotonic() - start) * 1000)
            return resp.status, json.loads(body), latency_ms
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8") if e.fp else ""
        return e.code, json.loads(body) if body else {"error": str(e)}, None
    except Exception as e:
        return 0, {"error": str(e)}, None


def http_post(path, data, timeout=10):
    """发送 POST 请求"""
    url = f"{BASE_URL}{path}"
    body_bytes = json.dumps(data).encode("utf-8")
    start = time.monotonic()
    try:
        req = urllib.request.Request(url, data=body_bytes, method="POST")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            latency_ms = int((time.monotonic() - start) * 1000)
            return resp.status, json.loads(body), latency_ms
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8") if e.fp else ""
        return e.code, json.loads(body) if body else {"error": str(e)}, None
    except Exception as e:
        return 0, {"error": str(e)}, None


def test_ping():
    """测试 /ping 端点"""
    print("\n=== 测试 1: GET /ping ===")
    code, data, latency = http_get("/ping")
    print(f"  状态码: {code}")
    print(f"  延迟: {latency}ms")
    print(f"  响应: {json.dumps(data, ensure_ascii=False, indent=4)}")
    ok = code == 200 and data.get("status") == "ok"
    print(f"  结果: {'✓ 通过' if ok else '✗ 失败'}")
    return ok


def test_info():
    """测试 /info 端点"""
    print("\n=== 测试 2: GET /info ===")
    code, data, latency = http_get("/info")
    print(f"  状态码: {code}")
    print(f"  延迟: {latency}ms")
    device = data.get("device", {})
    print(f"  设备型号: {device.get('model', 'N/A')}")
    print(f"  AutoJS版本: {device.get('autojsVersion', 'N/A')}")
    print(f"  分辨率: {device.get('resolution', 'N/A')}")
    ok = code == 200 and data.get("status") == "ok"
    print(f"  结果: {'✓ 通过' if ok else '✗ 失败'}")
    return ok


def test_exec():
    """测试 /exec 端点"""
    print("\n=== 测试 3: POST /exec ===")
    code, data, latency = http_post("/exec", {"script": "1 + 2"})
    print(f"  状态码: {code}")
    print(f"  延迟: {latency}ms")
    print(f"  响应: {json.dumps(data, ensure_ascii=False, indent=4)}")
    ok = code == 200 and data.get("status") == "success" and data.get("result") == "3"
    print(f"  结果: {'✓ 通过' if ok else '✗ 失败'}")
    return ok


def test_exec_error():
    """测试 /exec 端点 — 错误脚本"""
    print("\n=== 测试 4: POST /exec (错误脚本) ===")
    code, data, latency = http_post("/exec", {"script": "foo.bar()"})
    print(f"  状态码: {code}")
    print(f"  响应: {json.dumps(data, ensure_ascii=False, indent=4)}")
    ok = code == 500 and data.get("status") == "error"
    print(f"  结果: {'✓ 通过（正确返回错误）' if ok else '✗ 失败'}")
    return ok


def test_404():
    """测试 404 端点"""
    print("\n=== 测试 5: GET /nonexistent (404) ===")
    code, data, latency = http_get("/nonexistent")
    print(f"  状态码: {code}")
    print(f"  响应: {json.dumps(data, ensure_ascii=False, indent=4)}")
    ok = code == 404
    print(f"  结果: {'✓ 通过' if ok else '✗ 失败'}")
    return ok


def test_latency():
    """测试延迟稳定性（5 次 ping）"""
    print("\n=== 测试 6: 延迟稳定性（5 次 ping）===")
    latencies = []
    for i in range(5):
        code, data, latency = http_get("/ping")
        if latency is not None:
            latencies.append(latency)
            print(f"  第 {i+1} 次: {latency}ms")
        else:
            print(f"  第 {i+1} 次: 失败")
        time.sleep(0.5)
    if latencies:
        avg = sum(latencies) / len(latencies)
        print(f"  平均延迟: {avg:.0f}ms")
        print(f"  结果: ✓ 全部成功 ({len(latencies)}/5)" if len(latencies) == 5 else f"  结果: ⚠ 部分成功 ({len(latencies)}/5)")
        return len(latencies) == 5
    else:
        print(f"  结果: ✗ 全部失败")
        return False


def main():
    print(f"目标设备: {BASE_URL}")
    print("请确认 AutoJS 设备端 demo 脚本已运行")

    results = []
    results.append(("GET /ping",          test_ping()))
    results.append(("GET /info",          test_info()))
    results.append(("POST /exec",         test_exec()))
    results.append(("POST /exec (error)", test_exec_error()))
    results.append(("GET 404",            test_404()))
    results.append(("延迟稳定性",          test_latency()))

    # 汇总
    print("\n" + "=" * 40)
    passed = sum(1 for _, ok in results if ok)
    total = len(results)
    for name, ok in results:
        status = "✓" if ok else "✗"
        print(f"  {status} {name}")
    print(f"\n通过: {passed}/{total}")

    if passed == total:
        print("✓ 验证通过！Java ServerSocket HTTP 服务方案可行")
    else:
        print(f"⚠ {total - passed} 项失败，请检查设备端脚本是否正常运行")

    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    if DEVICE_IP == "192.168.43.231":
        print("⚠ 请先修改 DEVICE_IP 为你的 Android 设备 IP 地址")
        print(f"  当前配置: DEVICE_IP = '{DEVICE_IP}'")
        sys.exit(1)
    main()
