# 使用 Java 线程池替代 AutoJS threads.start() 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 将 `autojs-server.js`（设备端 HTTP 服务）中的 `threads.start()` 替换为 Java `Executors.newCachedThreadPool()`，解决 AutoJS 线程退出不干净导致的内存泄漏问题。

**架构：** 在文件头部创建全局线程池变量，主循环 accept 后将请求提交到线程池执行，退出时调用 `shutdownNow()` 立即中断。CachedThreadPool 空闲 60s 自动回收线程。

**技术栈：** AutoJS6 / Rhino JavaScript、Java Executors

---

### 任务 1：修改 autojs-server.js

**文件：**
- 修改：`autojs-server.js`（文件整体）

- [ ] **步骤 1：新增 importClass**

在文件头部现有 importClass 块后追加（第 24 行附近）：

```javascript
importClass(java.util.concurrent.Executors);
importClass(java.lang.Runnable);
```

- [ ] **步骤 2：创建线程池变量**

在 `var TAG = "[autojs-helper]";` 之后（第 27 行附近）新增：

```javascript
var THREAD_POOL = Executors.newCachedThreadPool();
```

- [ ] **步骤 3：替换主循环中的 threads.start()**

将第 330-336 行的：

```javascript
            var client = server.accept();
            threads.start(function () {
                handleConnection(client);
            });
```

改为：

```javascript
            var client = server.accept();
            THREAD_POOL.execute(new Runnable(function () {
                handleConnection(client);
            }));
```

- [ ] **步骤 4：在 exit 事件处理中增加 shutdownNow()**

将第 314-318 行的：

```javascript
events.on("exit", function () {
    log(TAG + " 退出信号已收到，通知主循环停止");
    running = false;
    device.cancelKeepingAwake();
});
```

改为：

```javascript
events.on("exit", function () {
    log(TAG + " 退出信号已收到，通知主循环停止");
    running = false;
    device.cancelKeepingAwake();
    try { THREAD_POOL.shutdownNow(); } catch (e) {}
});
```

- [ ] **步骤 5：验证改后文件语法正确**

```bash
# 在设备端加载运行 autojs-server.js
# 确认没有语法错误提示
# 访问 GET http://<device>:9319/ping
```
预期：`{"status":"ok","device":{...}}` 正常返回

- [ ] **步骤 6：提交**

```bash
git add autojs-server.js
git commit -m "fix: 使用 Java CachedThreadPool 替代 threads.start()，解决线程退出泄漏"
```

### 任务 2：同步修改 demo/autojs-server-demo.js

**文件：**
- 修改：`demo/autojs-server-demo.js`

- [ ] **步骤 1：新增 importClass**

在第 16 行后追加：

```javascript
importClass(java.util.concurrent.Executors);
importClass(java.lang.Runnable);
```

- [ ] **步骤 2：创建线程池变量**

在 `const TAG = "[AutoJS-Demo]";` 之后（第 20 行附近）新增：

```javascript
const THREAD_POOL = Executors.newCachedThreadPool();
```

- [ ] **步骤 3：替换主循环中的 threads.start()**

将第 126 行：

```javascript
            threads.start(function () {
                handleConnection(client);
            });
```

改为：

```javascript
            THREAD_POOL.execute(new Runnable(function () {
                handleConnection(client);
            }));
```

- [ ] **步骤 4：在 exit 事件处理中增加 shutdownNow()**

将第 110-114 行的：

```javascript
events.on("exit", function () {
    log(TAG + " 退出信号已收到");
    running = false;
    try { device.cancelKeepingAwake(); } catch (e) {}
});
```

改为：

```javascript
events.on("exit", function () {
    log(TAG + " 退出信号已收到");
    running = false;
    try { device.cancelKeepingAwake(); } catch (e) {}
    try { THREAD_POOL.shutdownNow(); } catch (e) {}
});
```

- [ ] **步骤 5：提交**

```bash
git add demo/autojs-server-demo.js
git commit -m "fix(demo): 同步使用 Java CachedThreadPool 替代 threads.start()"
```

### 任务 3：实机验证

**文件：** 无，在 Android 设备上运行验证

- [ ] **步骤 1：在设备上运行 autojs-server.js**

在 AutoJS6 中加载修改后的脚本，确认启动日志正常。

- [ ] **步骤 2：并发请求测试**

从 PC 连续发送并发请求，验证稳定性：

```bash
# 并发 5 个 ping
for i in 1 2 3 4 5; do curl -s "http://<device>:9319/ping" & done; wait
```

预期：所有请求正常返回 `{"status":"ok",...}`

- [ ] **步骤 3：停止/重启测试**

停止脚本，重新运行，反复 3 次，确认：
- 每次启动后服务正常响应
- ADB logcat 中无线程泄漏相关日志

- [ ] **步骤 4：提交（若验证中有额外修改）**

```bash
git add -A
git commit -m "fix: 验证通过，调整细节"
```
