# 使用 Java 线程池替代 AutoJS threads.start()

## 背景

`autojs-server.js` 是运行在 Android AutoJS 上的 HTTP 服务，基于 Java `ServerSocket`
实现。主循环中每 accept 一个客户端连接，就调用 `threads.start()` 创建一个
AutoJS 线程来处理请求。

实际运行中发现 AutoJS 的线程退出不干净——线程结束后资源未完全回收，
长时间运行后内存堆积、性能下降。

## 解决方案

将 `threads.start()` 替换为 Java 标准线程池 `Executors.newCachedThreadPool()`。
利用 JVM 管理线程生命周期，空闲线程 60s 后自动回收，彻底解决泄漏问题。

### 方案选择：newCachedThreadPool

| 维度 | 选型理由 |
|------|---------|
| 场景 | 个人/少量设备使用，并发量小，请求处理时间差异大（ping 毫秒级，截图秒级） |
| 核心优势 | 按需创建线程，空闲自动回收，代码改动最小 |
| 退出策略 | `shutdownNow()` 立即中断所有正在处理的请求，保证退出干净利落 |

### 文件改动

只有一个文件：`autojs-server.js`。`demo/autojs-server-demo.js` 同步修改。

#### 1. 新增导入（约第 24 行）

```javascript
importClass(java.util.concurrent.Executors);
importClass(java.lang.Runnable);
```

#### 2. 创建线程池（约第 27 行）

```javascript
var THREAD_POOL = Executors.newCachedThreadPool();
```

#### 3. 主循环替换（第 330-343 行）

**改前：**
```javascript
threads.start(function () {
    handleConnection(client);
});
```

**改后：**
```javascript
THREAD_POOL.execute(new Runnable(function () {
    handleConnection(client);
}));
```

#### 4. 退出逻辑增强（第 314-318 行）

```javascript
events.on("exit", function () {
    log(TAG + " 退出信号已收到，通知主循环停止");
    running = false;
    device.cancelKeepingAwake();
    // 立即中断正在执行的任务，不再等待
    try { THREAD_POOL.shutdownNow(); } catch (e) {}
});
```

### 调用链

```
server.accept()
  → THREAD_POOL.execute(Runnable)
    → CachedThreadPool 分配/复用线程
      → handleConnection(client)  // 业务逻辑不变
      → 线程空闲 60s 后自动回收
```

### 异常处理

- `CachedThreadPool` 内部线程抛异常不会导致池关闭，不影响其他请求
- `shutdownNow()` 中断 `handleConnection` 中阻塞的 socket I/O，
  会抛出 `SocketException`，已被现有 `catch (e)` 吞掉，不会崩溃
- `shutdownNow()` 后新连接提交任务抛出 `RejectedExecutionException`，
  已被现有外层 `catch (e)` 覆盖

### 不变部分

- ServerSocket 主循环逻辑（1s 超时轮询 running 标志）
- `handleConnection` 内部所有业务逻辑（路由、截图、找图、exec）
- HTTP 协议实现、响应格式、CORS 处理

## 测试

在 Android 设备上运行修改后的脚本，验证：
1. 启动后 `GET /ping` 正常响应
2. 连续并发请求（`POST /exec` + `GET /screenshot`）无异常
3. 关闭服务（触发 exit 事件）日志无报错
4. 反复启动/停止 3 次，检查 `adb logcat` 无线程泄漏
