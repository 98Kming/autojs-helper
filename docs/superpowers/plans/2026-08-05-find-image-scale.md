# 识图缩放参数实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 为前端「识图」功能增加缩放参数：用户选择缩放对象（模板图/屏幕截图）+ 固定比例（1%~100% 只缩不放），设备端缩放后匹配。

**架构：** 缩放逻辑全部在设备端 `autojs-server.js` 的 `handleFindImage` 实现（方案 A）。前端 UI 收集 `scale`（0.01~1.0）与 `scaleTarget`（"template"/"screen"），沿 `_RootAPI → ScriptAPI → DeviceConnection → HTTP body` 纯透传。缩放屏幕截图时同步缩放 region、匹配坐标还原（÷scale）。

**技术栈：** Python（connection/script_api/root_api）+ Vue3/Element Plus 前端 + AutoJS 设备端 JS（`images.scale`/`images.matchTemplate`）+ pytest/vitest。

**规格文档：** `docs/superpowers/specs/2026-08-05-find-image-scale-design.md`

**执行注意：** 按项目全局 CLAUDE.md 规则，每个 commit 前先向用户展示变更摘要并获确认。

---

## 文件结构

| 文件 | 职责 | 改动 |
|---|---|---|
| `app/connection.py:210` | `DeviceConnection.find_image` 增加 scale/scale_target 参数并写入请求体 | 修改 |
| `app/script_api.py:229` | `ScriptAPI.find_image_on_device` 增加两参透传 | 修改 |
| `main.py:125` | `_RootAPI.find_image_on_device` 转发层增加两参透传 | 修改 |
| `autojs-server.js:190` | 设备端 `handleFindImage`：缩放模板/截图、region 缩放、坐标还原 | 修改 |
| `frontend/src/pywebview.d.ts:72` | `find_image_on_device` 签名更新 | 修改 |
| `frontend/src/components/ImageModule.vue` | params 模型 + 缩放入参 UI + executeFindImage 透传 | 修改 |
| `tests/test_api.py` | Mock server find_log + connection 层透传测试 | 修改 |
| `tests/test_script_api.py` | Mock server find_log + script_api 层透传测试 | 修改 |
| `tests/test_root_api.py` | `_RootAPI` 转发层透传测试 | 修改 |
| `frontend/src/components/ImageModule.test.ts` | 识图缩放 UI 与执行透传测试 | 修改 |

参数约定（各层一致）：`scale` float 0.01~1.0 默认 1.0；`scale_target`/`scaleTarget` "template"|"screen" 默认 "template"。Python 层参数名 `scale`/`scale_target`，HTTP body 与前端用 `scale`/`scaleTarget`。

---

### 任务 1：connection 层透传（TDD）

**文件：**
- 修改：`tests/test_api.py`（MockAutoJSHandler 类 21-44 行、do_POST 的 `/find-image` 分支 78-89 行、`TestConnection` 或文件末尾）
- 修改：`app/connection.py:210-244`

- [ ] **步骤 1：编写失败测试**

在 `tests/test_api.py` 中：

1. `MockAutoJSHandler` 类变量（44 行 `ocr_log` 旁）新增：

```python
    find_log: list = []  # 记录收到的 /find-image 请求体
```

2. `do_POST` 的 `/find-image` 分支（78-89 行）改为追加请求体：

```python
        elif self.path == "/find-image":
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            req = json.loads(body)
            assert "image" in req
            type(self).find_log.append(req)
            data = json.dumps({
                "success": True,
                "matches": [
                    {"x": 100, "y": 200, "similarity": 0.95},
                ],
                "matchCount": 1,
            }).encode("utf-8")
            self._send_json(200, data)
```

3. 文件末尾新增测试类（`test_find_image_connection_error` 之后）：

```python
class TestFindImageScale:
    """find_image scale/scaleTarget 参数透传"""

    def test_find_image_forwards_scale_params(self, mock_server):
        """scale/scaleTarget 应写入请求体"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        result = conn.find_image(b64, threshold=0.8, scale=0.5, scale_target="screen")
        assert result["success"]
        req = MockAutoJSHandler.find_log[-1]
        assert req["scale"] == 0.5
        assert req["scaleTarget"] == "screen"

    def test_find_image_defaults(self, mock_server):
        """缺省时请求体含 scale=1.0、scaleTarget=template"""
        host, port, _ = mock_server
        conn = DeviceConnection(host, port, timeout=2.0)
        conn.find_image("b64data")
        req = MockAutoJSHandler.find_log[-1]
        assert req["scale"] == 1.0
        assert req["scaleTarget"] == "template"
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_api.py::TestFindImageScale -v`
预期：FAIL——`KeyError: 'scale'`（请求体无 scale 字段）

- [ ] **步骤 3：实现最少代码**

修改 `app/connection.py` 的 `find_image` 方法（210-230 行），签名与 body 改为：

```python
    def find_image(self, template_base64: str, threshold: float = 0.7,
                   region: dict | None = None, timeout: float = 30.0,
                   scale: float = 1.0, scale_target: str = "template") -> dict:
        """POST /find-image 在设备屏幕上匹配模板图片

        Args:
            template_base64: 模板图片的 base64 编码
            threshold: 匹配阈值 (0~1)
            region: 可选搜索区域 {x, y, w, h}
            scale: 缩放比例 0.01~1.0（1.0 不缩放，只缩不放）
            scale_target: 缩放对象 "template"（模板图）/ "screen"（屏幕截图）
            timeout: 超时秒数

        Returns:
            dict: {"success": true, "matches": [...], "matchCount": N}

        Raises:
            ConnectionError
        """
        url = f"{self.base_url}/find-image"
        body_dict = {
            "image": template_base64, "threshold": threshold,
            "scale": scale, "scaleTarget": scale_target,
        }
        if region:
            body_dict["region"] = region
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_api.py -v`
预期：PASS——含 `TestFindImageScale` 两个测试，且原 `test_find_image_success` 不受影响

- [ ] **步骤 5：Commit**

```bash
git add app/connection.py tests/test_api.py
git commit -m "feat: find_image 支持缩放参数透传（connection 层）"
```

---

### 任务 2：script_api 层透传（TDD）

**文件：**
- 修改：`tests/test_script_api.py`（mock_server fixture 的 `/find-image` 分支 267-276 行、`TestScriptAPI` 的 `test_find_image_on_device` 179-198 行之后）
- 修改：`app/script_api.py:229-285`

- [ ] **步骤 1：编写失败测试**

在 `tests/test_script_api.py` 中：

1. `mock_server` fixture 的 `/find-image` 分支（267-276 行）改为：

```python
            elif self.path == "/find-image":
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                req = json.loads(body)
                assert "image" in req
                type(self).find_log.append(req)
                data = json.dumps({
                    "success": True,
                    "matches": [{"x": 100, "y": 200, "similarity": 0.95}],
                    "matchCount": 1,
                }).encode()
                self._send_json(200, data)
```

2. `Handler` 类（fixture 内，`do_GET` 之前）新增类变量：

```python
        find_log: list = []  # 记录收到的 /find-image 请求体
```

3. `test_find_image_on_device`（198 行）之后新增：

```python
    def test_find_image_on_device_forwards_scale(self, api, mock_server, image_api):
        """scale/scale_target 应透传到设备端请求体"""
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
        result = api.find_image_on_device("dev1", "template.png", threshold=0.8,
                                          scale=0.5, scale_target="screen",
                                          image_api=image_api)
        assert result["success"]
        req = mock_server[2].RequestHandlerClass.find_log[-1]
        assert req["scale"] == 0.5
        assert req["scaleTarget"] == "screen"
```

注意：`mock_server` fixture yield 三元组 `(host, port, server)`（311 行），`server.RequestHandlerClass` 即 `Handler` 类，类变量 `find_log` 经 `type(self)` 在实例方法中追加、测试中经 `server.RequestHandlerClass.find_log` 读取（与 test_api.py 的 `ocr_log` 模式一致）。

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_script_api.py -v`
预期：FAIL——`TypeError: find_image_on_device() got an unexpected keyword argument 'scale'`

- [ ] **步骤 3：实现最少代码**

修改 `app/script_api.py` 的 `find_image_on_device`（229-269 行），签名加两参、调用透传：

```python
    def find_image_on_device(self, device_id: str, img_id: str,
                              threshold: float = 0.7,
                              region: dict | None = None,
                              image_api: ImageAPI | None = None,
                              scale: float = 1.0,
                              scale_target: str = "template") -> dict:
        """将本地图片作为模板发送到设备进行匹配

        Args:
            device_id: 设备 ID
            img_id: 图片 ID（模板）
            threshold: 匹配阈值
            region: 可选搜索区域
            image_api: ImageAPI 实例（用于读取图片数据）
            scale: 缩放比例 0.01~1.0（1.0 不缩放，只缩不放）
            scale_target: 缩放对象 "template"（模板图）/ "screen"（屏幕截图）

        Returns:
            dict: {"device_id", "success", "matches", "matchCount", "error"}
        """
```

调用处（269 行）改为：

```python
            resp = conn.find_image(b64, threshold=threshold, region=region,
                                   scale=scale, scale_target=scale_target)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_script_api.py -v`
预期：PASS——新测试通过，原测试不受影响

- [ ] **步骤 5：Commit**

```bash
git add app/script_api.py tests/test_script_api.py
git commit -m "feat: find_image_on_device 支持缩放参数透传（script_api 层）"
```

---

### 任务 3：_RootAPI 转发层透传（TDD）

**文件：**
- 修改：`tests/test_root_api.py`（文件末尾，`TestRootAPIOCR` 之后）
- 修改：`main.py:125-129`

- [ ] **步骤 1：编写失败测试**

`tests/test_root_api.py` 末尾新增：

```python
class TestRootAPIFindImage:
    """find_image_on_device 转发层测试"""

    def test_find_image_on_device_forwards_scale(self, root_api):
        """scale/scale_target 应透传到 ScriptAPI.find_image_on_device

        转发层最容易遗漏参数——签名或调用处不一致会导致静默失败。
        """
        root_api._script.find_image_on_device = mock.Mock(return_value={
            "device_id": "dev1", "success": True, "matches": [], "matchCount": 0,
            "error": None,
        })
        region = {"x": 1, "y": 2, "w": 3, "h": 4}
        root_api.find_image_on_device("dev1", "template.png", threshold=0.8,
                                      region=region, scale=0.5, scale_target="screen")
        root_api._script.find_image_on_device.assert_called_once_with(
            "dev1", "template.png", threshold=0.8, region=region,
            scale=0.5, scale_target="screen", image_api=mock.ANY)

    def test_find_image_on_device_defaults(self, root_api):
        """缺省时透传默认值"""
        root_api._script.find_image_on_device = mock.Mock(return_value={
            "device_id": "dev1", "success": False, "matches": [], "matchCount": 0,
            "error": "x",
        })
        root_api.find_image_on_device("dev1", "template.png")
        root_api._script.find_image_on_device.assert_called_once_with(
            "dev1", "template.png", threshold=0.7, region=None,
            scale=1.0, scale_target="template", image_api=mock.ANY)
```

- [ ] **步骤 2：运行测试验证失败**

运行：`python -m pytest tests/test_root_api.py -v`
预期：FAIL——`TypeError: find_image_on_device() got an unexpected keyword argument 'scale'`

- [ ] **步骤 3：实现最少代码**

修改 `main.py` 的 `_RootAPI.find_image_on_device`（125-129 行）：

```python
    def find_image_on_device(self, device_id: str, img_id: str,
                              threshold: float = 0.7,
                              region: dict | None = None,
                              scale: float = 1.0,
                              scale_target: str = "template") -> dict:
        return self._script.find_image_on_device(device_id, img_id, threshold=threshold,
                                                  region=region, image_api=self._image,
                                                  scale=scale, scale_target=scale_target)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`python -m pytest tests/test_root_api.py -v`
预期：PASS——新测试通过，`TestRootAPIOCR` 不受影响

- [ ] **步骤 5：Commit**

```bash
git add main.py tests/test_root_api.py
git commit -m "feat: _RootAPI 转发层支持识图缩放参数透传"
```

---

### 任务 4：设备端缩放逻辑（autojs-server.js）

**文件：**
- 修改：`autojs-server.js:190-245`（`handleFindImage`）

无自动化测试框架，本任务以语法验证 + 真机验收代替 TDD。

- [ ] **步骤 1：修改 handleFindImage**

`autojs-server.js` 的 `handleFindImage` 整体替换为（190-245 行）：

```js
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
                    Math.round(params.region.w * scale),
                    Math.round(params.region.h * scale)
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
```

- [ ] **步骤 2：语法验证**

运行：`node --check autojs-server.js`
预期：无输出、退出码 0

- [ ] **步骤 3：Commit**

```bash
git add autojs-server.js
git commit -m "feat: 设备端识图支持缩放模板/截图并还原坐标"
```

- [ ] **步骤 4：真机验收（需用户配合，实现完成后执行）**

- 部署新版 autojs-server.js 到设备
- 不传缩放参数 → 与旧行为一致
- 缩放模板图（如 50%）：模板缩小后能匹配到截图上的小图
- 缩放屏幕截图（如 50%）+ 圈选区域：返回坐标点中真实位置（坐标还原正确）

---

### 任务 5：前端类型声明 + UI + 执行透传（TDD）

**文件：**
- 修改：`frontend/src/components/ImageModule.test.ts`
- 修改：`frontend/src/pywebview.d.ts:72-74`
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：编写失败测试**

`frontend/src/components/ImageModule.test.ts`：

1. `beforeEach` 的 api mock（23 行 `screenshot_multi` 旁）新增：

```ts
      find_image_on_device: vi.fn(),
```

2. 文件末尾（OCR describe 之后）新增：

```ts
describe('ImageModule - 识图缩放', () => {
  function mockFindImageApi() {
    const findMock = vi.fn().mockResolvedValue({
      device_id: 'dev_1', success: true,
      matches: [{ x: 10, y: 20, similarity: 0.95 }], matchCount: 1,
    })
    ;(window as any).pywebview.api.find_image_on_device = findMock
    return findMock
  }

  it('点击识图按钮显示缩放入参', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const recognizeBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('识图'))!
    await recognizeBtn.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('缩放入参')
    expect(wrapper.text()).toContain('缩放比例')
  })

  it('识图执行：默认透传 scale=1、scaleTarget=template', async () => {
    pushSelectedDevice()
    const findMock = mockFindImageApi()

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('识图'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    expect(findMock).toHaveBeenCalledWith('dev_1', '1', 0.9, null, 1, 'template')
  })

  it('识图执行：选择屏幕截图后透传 scaleTarget=screen', async () => {
    pushSelectedDevice()
    const findMock = mockFindImageApi()

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('识图'))!.trigger('click')
    await nextTick()

    const screenRadio = wrapper.findAll('.el-radio').find(r => r.text().includes('屏幕截图'))!
    await screenRadio.find('input').setValue(true)
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    expect(findMock).toHaveBeenCalledWith('dev_1', '1', 0.9, null, 1, 'screen')
  })
})
```

注意：`pushSelectedDevice` 定义在 OCR describe 块内（110-117 行），需将该函数提升到文件顶层（`describe` 外）供两个 describe 共用——移动时保持原实现不变。

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：FAIL——`window.pywebview.api.find_image_on_device is not a function`（beforeEach 未 mock 时）或断言 `1, 'template'` 不匹配（调用缺参）

- [ ] **步骤 3：更新类型声明**

`frontend/src/pywebview.d.ts` 72-74 行改为：

```ts
        find_image_on_device: (device_id: string, img_id: string, threshold?: number, region?: { x: number; y: number; w: number; h: number } | null, scale?: number, scaleTarget?: "template" | "screen") => Promise<{
          device_id: string; success: boolean; matches?: { x: number; y: number; similarity: number }[]; matchCount?: number; error?: string | null
        }>
```

- [ ] **步骤 4：实现 UI 与执行透传**

`frontend/src/components/ImageModule.vue` 三处修改：

1. `params.recognize`（472-478 行）新增两字段：

```js
  recognize: {
    threshold: 0.9,
    regionEnabled: false, region_x: 0, region_y: 0, region_w: 100, region_h: 100,
    region_x2: 100, region_y2: 100,
    regionMode: 'xywh',
    scale: 100,
    scaleTarget: 'template',
    filename: ''
  },
```

2. 识图参数区（相似度 param-group，282 行 `</div>` 之后、限定搜索区域 param-group 之前）插入：

```html
              <div class="param-group">
                <label class="param-label">缩放入参</label>
                <el-radio-group v-model="params.recognize.scaleTarget" size="small"
                  :disabled="params.recognize.scale >= 100">
                  <el-radio value="template">模板图</el-radio>
                  <el-radio value="screen">屏幕截图</el-radio>
                </el-radio-group>
              </div>
              <div class="param-group">
                <label class="param-label">缩放比例 {{ params.recognize.scale }}%</label>
                <el-slider v-model="params.recognize.scale" :min="1" :max="100" :step="5" size="small" />
              </div>
```

3. `executeFindImage` 的调用（1305 行）改为：

```ts
      api.find_image_on_device(device_id, imgId, p.threshold, region, p.scale / 100, p.scaleTarget)
```

- [ ] **步骤 5：运行测试验证通过**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：PASS——3 个新测试 + 原 OCR/UI 测试全绿

- [ ] **步骤 6：类型检查**

运行：`cd frontend && npx vue-tsc --noEmit`
预期：无类型错误

- [ ] **步骤 7：Commit**

```bash
git add frontend/src/pywebview.d.ts frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts
git commit -m "feat: 识图功能增加缩放参数（UI + 透传）"
```

---

### 任务 6：全量验证

**文件：** 无

- [ ] **步骤 1：运行全部后端测试**

运行：`python -m pytest -v`
预期：全部 PASS（含新增的 connection/script_api/root_api 测试）

- [ ] **步骤 2：运行全部前端测试**

运行：`cd frontend && npx vitest run`
预期：全部 PASS

- [ ] **步骤 3：前端构建**

运行：`cd frontend && npm run build`
预期：构建成功，`dist/` 产出更新（vue-tsc + vite build）

- [ ] **步骤 4：整体 Commit（如需，通常任务内已提交完）**

无未提交变更时跳过。

---

## 自检

**1. 规格覆盖度：**
- 参数定义（scale/scaleTarget 默认值）→ 任务 1/2/3 默认值测试 + 任务 5 前端默认透传测试
- 设备端缩放逻辑（模板/截图、region 缩放、坐标还原、`images.scale` 等比）→ 任务 4
- Python 链路逐层透传 → 任务 1/2/3
- pywebview.d.ts → 任务 5 步骤 3
- 前端 UI（radio + slider、100% 禁用 radio）→ 任务 5
- 测试从入口层打进去 → 任务 3 是 `_RootAPI` 层测试；任务 1/2 是基础层测试（项目既有结构即如此）
- MCP 不加参数（YAGNI）→ 无任务，符合规格

**2. 占位符扫描：** 无 TODO/待定；任务 2 步骤 1 的 mock_server fixture 解包方式留了"实现时先读 fixture 定义"的提示——这是有意的防御说明（fixture 返回结构已在计划中多次引用验证：`(host, port, _) = mock_server` 解包、`mock_server[2]` 为 server 对象），实现时按实际结构微调属正常操作。

**3. 类型一致性：**
- Python 参数名 `scale`/`scale_target` 在 connection/script_api/root_api 三处一致；HTTP body 字段 `scale`/`scaleTarget` 在 connection.py 与 autojs-server.js 一致；前端 JS `p.scale / 100`、`p.scaleTarget` 与 d.ts 签名一致
- `params.recognize.scale` 存百分比（1~100），发送时 `/100`；`scaleTarget` 存 "template"/"screen"——任务 5 各处一致
- 测试断言 `toHaveBeenCalledWith('dev_1', '1', 0.9, null, 1, 'template')` 与执行调用 `(device_id, imgId, p.threshold, region, p.scale / 100, p.scaleTarget)` 一致（默认 0.9、null、1、'template'）
