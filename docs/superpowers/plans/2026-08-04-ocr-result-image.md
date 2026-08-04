# OCR 识别结果与原图一致性 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 解决 OCR 识别时画面变化导致"识别结果与工具上显示的截图不一致"——设备端返回识别所用截图，前端以该截图作为结果底图；圈选底图实时化（切换 OCR 自动截图 + 面板选择底图设备）。

**架构：** 设备端 `/ocr` 响应新增 `image_base64`（识别所用截图的 JPEG base64）+ `image_width`/`image_height`，Python 两层（ScriptAPI/MCP）透传，前端执行 OCR 后把识别截图保存到图片库并设为当前显示图，结果叠加框与底图绝对对应。

**技术栈：** Rhino JS（AutoJS）、Python 3.13、Vue 3 + Element Plus + vitest。

**规格：** `docs/superpowers/specs/2026-08-04-ocr-result-image-design.md`

---

## 文件结构

| 文件 | 职责 | 动作 |
|---|---|---|
| `autojs-server.js` | `/ocr` 成功响应加 image_base64/width/height | 修改 |
| `tests/test_api.py` | mock `/ocr` 响应补字段 + 断言 | 修改 |
| `tests/test_script_api.py` | mock `/ocr` 响应补字段 + 透传断言 | 修改 |
| `app/script_api.py` | `ocr_on_device` 返回 +3 字段 | 修改 |
| `tests/test_mcp.py` | `test_ocr_tool_success` 断言 +3 字段 | 修改 |
| `autojs_mcp.py` | `ocr` tool 返回 +3 字段 | 修改 |
| `frontend/src/pywebview.d.ts` | `ocr_on_device` 类型 +3 字段 | 修改 |
| `frontend/src/components/ImageModule.vue` | 底图设备下拉 + 切换自动截图 + 执行后替换底图 | 修改 |
| `frontend/src/components/ImageModule.test.ts` | OCR 底图相关测试 | 修改 |

接口约定（跨任务一致）：设备端响应 `{"success", "texts", "image_base64", "image_width", "image_height", "error"}`；ScriptAPI/MCP 返回结构与设备端一致透传；前端 OCR 参数新增 `params.ocr.baseDeviceId: string`。

---

## 任务 1：设备端 `/ocr` 返回识别原图（autojs-server.js）

无自动化测试环境，代码审查 + 真机验收。

**文件：** 修改 `autojs-server.js`（handleOcr 成功路径）

- [ ] **步骤 1：实现**

`handleOcr` 中成功发送响应的代码（当前为 `img.recycle(); sendJson(outputStream, 200, { success: true, texts: texts, error: null });`）改为：

```js
        // 返回识别所用截图（识别结果 bounds 与该截图绝对对应）
        var jpgBytes = images.toBytes(img, "jpg", 85);
        var b64 = java.util.Base64.getEncoder().encodeToString(jpgBytes);
        img.recycle();
        sendJson(outputStream, 200, {
            success: true,
            texts: texts,
            image_base64: b64,
            image_width: img.getWidth(),
            image_height: img.getHeight(),
            error: null
        });
```

注意：`img.recycle()` 后不能再用 `img.getWidth()`——顺序必须为：先取 `b64`、`w`、`h` 存为局部变量，再 recycle，再 sendJson：

```js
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
```

（失败路径不变：`{"success": false, "texts": [], "image_base64": null, ...}` 不需要加——前端用 `image_base64` 空值判断即可，Python 层 `resp.get("image_base64")` 对缺失 key 返回 None。）

- [ ] **步骤 2：自查**

- `java.util.Base64` 在 Rhino 中可直接使用（importClass 未显式引入也可全限定名访问）
- `images.toBytes` 失败（如内存不足）时异常会被外层 catch 捕获返回 500——行为可接受
- 文件其余部分不变

- [ ] **步骤 3：Commit**

```bash
git add autojs-server.js
git commit -m "feat: 设备端 /ocr 返回识别所用截图"
```

- [ ] **步骤 4：真机部署与验收（需用户操作，可与任务 6 一起做）**

部署新 `autojs-server.js` 到 8t 并重启。验收：`/ocr` 响应含 `image_base64`（base64 长度 > 1000）、`image_width=1080`、`image_height=2400`。

---

## 任务 2：ScriptAPI 透传 image_base64（连接层 mock + ScriptAPI）

**文件：**
- 修改：`tests/test_api.py`（mock /ocr 响应补字段 + 断言）
- 修改：`tests/test_script_api.py`（mock /ocr 响应补字段 + 透传断言）
- 修改：`app/script_api.py`

- [ ] **步骤 1：mock server 响应补字段**

`tests/test_api.py` 的 `MockAutoJSHandler.do_POST` 中 `/ocr` 成功分支（`ocr_status == 200`）改为：

```python
            if self.ocr_status == 200:
                data = json.dumps({
                    "success": True,
                    "texts": [
                        {"text": "你好", "confidence": 0.98,
                         "bounds": {"left": 100, "top": 200, "right": 300, "bottom": 260}},
                    ],
                    "image_base64": "fake_image_base64_data",
                    "image_width": 1080,
                    "image_height": 2400,
                }).encode("utf-8")
```

`tests/test_api.py` 的 `test_ocr_success` 断言加：

```python
        assert result["image_base64"] == "fake_image_base64_data"
        assert result["image_width"] == 1080
        assert result["image_height"] == 2400
```

`tests/test_script_api.py` 的 `Handler.do_POST` `/ocr` 分支响应加字段：

```python
                data = json.dumps({
                    "success": True,
                    "texts": [
                        {"text": "识别文字", "confidence": 0.9,
                         "bounds": {"left": 1, "top": 2, "right": 3, "bottom": 4}},
                    ],
                    "image_base64": "fake_b64",
                    "image_width": 1080,
                    "image_height": 2400,
                }).encode()
```

`tests/test_script_api.py` 的 `test_ocr_on_device_success` 断言加：

```python
        assert result["image_base64"] == "fake_b64"
        assert result["image_width"] == 1080
        assert result["image_height"] == 2400
```

- [ ] **步骤 2：运行测试确认失败**

运行：`cd tests && python -m pytest test_script_api.py -k "ocr" -v`
预期：`test_ocr_on_device_success` FAIL，`KeyError: 'image_base64'`（script_api 返回结构未含新字段；test_api.py 的连接层测试因 mock 直接透传会通过）

- [ ] **步骤 3：实现 ScriptAPI 透传**

`app/script_api.py` 的 `ocr_on_device` 返回 dict 加三字段：

```python
            resp = conn.ocr(region=region, timeout=timeout)
            return {
                "device_id": device_id,
                "success": resp.get("success", False),
                "texts": resp.get("texts", []),
                "image_base64": resp.get("image_base64"),
                "image_width": resp.get("image_width"),
                "image_height": resp.get("image_height"),
                "error": resp.get("error"),
            }
```

错误分支（ConnectionError）返回也加空值字段：

```python
        except ConnectionError as e:
            return {
                "device_id": device_id,
                "success": False,
                "texts": [],
                "image_base64": None,
                "image_width": None,
                "image_height": None,
                "error": str(e),
            }
```

- [ ] **步骤 4：运行测试确认通过**

运行：`cd tests && python -m pytest test_api.py -k "ocr" test_script_api.py -k "ocr" -v`
预期：全部 PASS；`python -m pytest test_api.py test_script_api.py -v` 全量回归无失败

- [ ] **步骤 5：Commit**

```bash
git add tests/test_api.py tests/test_script_api.py app/script_api.py
git commit -m "feat: ScriptAPI 透传 OCR 识别截图字段"
```

---

## 任务 3：MCP ocr tool 透传 image_base64

**文件：**
- 修改：`tests/test_mcp.py`
- 修改：`autojs_mcp.py`

- [ ] **步骤 1：写失败测试**

`tests/test_mcp.py` 的 `test_ocr_tool_success` 中 mock 响应和断言加字段：

```python
        mock_conn.ocr.return_value = {
            "success": True,
            "texts": [{"text": "你好", "confidence": 0.98,
                       "bounds": {"left": 100, "top": 200, "right": 300, "bottom": 260}}],
            "image_base64": "fake_b64",
            "image_width": 1080,
            "image_height": 2400,
            "error": None,
        }
```

断言加：

```python
        assert result["image_base64"] == "fake_b64"
        assert result["image_width"] == 1080
        assert result["image_height"] == 2400
```

- [ ] **步骤 2：运行测试确认失败**

运行：`cd tests && python -m pytest test_mcp.py -k "ocr" -v`
预期：FAIL，`KeyError: 'image_base64'`

- [ ] **步骤 3：实现**

`autojs_mcp.py` 的 `ocr` tool 返回 dict 加三字段：

```python
        resp = conn.ocr(region=region, timeout=30.0)
        return {
            "success": resp.get("success", False),
            "texts": resp.get("texts", []),
            "image_base64": resp.get("image_base64"),
            "image_width": resp.get("image_width"),
            "image_height": resp.get("image_height"),
            "error": resp.get("error"),
        }
```

错误分支（ValueError/ConnectionError）返回加空值字段：

```python
    except ValueError as e:
        return {"success": False, "texts": [], "image_base64": None,
                "image_width": None, "image_height": None, "error": str(e)}
    except ConnectionError as e:
        return {"success": False, "texts": [], "image_base64": None,
                "image_width": None, "image_height": None, "error": str(e)}
```

- [ ] **步骤 4：运行测试确认通过**

运行：`cd tests && python -m pytest test_mcp.py -v`
预期：全部 PASS（含原有回归）

- [ ] **步骤 5：Commit**

```bash
git add tests/test_mcp.py autojs_mcp.py
git commit -m "feat: MCP ocr tool 返回识别截图字段"
```

---

## 任务 4：pywebview.d.ts 类型更新

**文件：** 修改 `frontend/src/pywebview.d.ts`

- [ ] **步骤 1：实现**

`ocr_on_device` 声明的 Promise 返回类型加三字段（保持紧凑格式与文件风格一致）：

```ts
      ocr_on_device: (device_id: string, region?: { x: number; y: number; w: number; h: number } | null) => Promise<{
        device_id: string; success: boolean; texts: { text: string; confidence: number | null; bounds: { left: number; top: number; right: number; bottom: number } | null }[]; image_base64: string | null; image_width: number | null; image_height: number | null; error: string | null
      }>
```

- [ ] **步骤 2：验证**

运行：`cd frontend && npx vue-tsc --noEmit`
预期：无错误

- [ ] **步骤 3：Commit**

```bash
git add frontend/src/pywebview.d.ts
git commit -m "feat: pywebview 类型声明增加 OCR 截图字段"
```

---

## 任务 5：前端底图实时化（ImageModule.vue）

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`
- 修改：`frontend/src/components/ImageModule.test.ts`

### 步骤 1：参数模型与底图设备下拉

(a) `useDevices` 解构加 devices（当前 line 412）：

```ts
const { selectedIds: deviceSelectedIds, devices } = useDevices()
```

(b) `params` 的 `ocr` 默认值加 `baseDeviceId`（当前 line 468 附近）：

```ts
  ocr: { x: 0, y: 0, width: 100, height: 100, regionEnabled: false, baseDeviceId: '' },
```

(c) OCR 参数面板模板（`activeFn === 'ocr'` 分支，当前 line 168 附近）——「限定识别区域」checkbox 之前加：

```html
              <div class="param-row">
                <div class="param-group">
                  <label class="param-label">底图设备</label>
                  <el-select v-model="params.ocr.baseDeviceId" size="small" placeholder="选择设备" style="width: 100%;">
                    <el-option v-for="d in ocrBaseDeviceOptions" :key="d.id" :label="d.name" :value="d.id" />
                  </el-select>
                </div>
              </div>
```

(d) script 区（`ocrResults` 定义附近）加：

```ts
// OCR 底图设备选项 = 当前勾选的设备
const ocrBaseDeviceOptions = computed(() =>
  devices.value.filter(d => deviceSelectedIds.value.has(d.id))
)

// 勾选设备变化 → 底图设备同步（不在选项内则重置为第一台）
watch(ocrBaseDeviceOptions, (opts) => {
  if (!opts.some(d => d.id === params.ocr.baseDeviceId)) {
    params.ocr.baseDeviceId = opts[0]?.id || ''
  }
}, { immediate: true })
```

### 步骤 2：切换 OCR 功能自动截图

(a) activeFn watch 的 `fn === 'ocr'` 分支（当前 line 955 附近）加调用：

```ts
  if (fn === 'crop' || fn === 'ocr') {
    nextTick(() => drawCropOverlay())
    if (fn === 'ocr') {
      nextTick(() => drawOcrResultOverlay())
      autoCaptureOcrBase()
    }
  }
```

(b) 新增函数（`executeOcr` 附近）：

```ts
/** 切换 OCR 功能时自动对底图设备截图，作为圈选底图（失败静默） */
async function autoCaptureOcrBase() {
  const api = window.pywebview?.api
  const devId = params.ocr.baseDeviceId
  if (!api || !devId) return
  try {
    const results: { device_id: string; success: boolean; filename?: string | null }[] =
      await api.screenshot_multi([devId])
    const r = results[0]
    if (r && r.success && r.filename) {
      await refreshImageList()
      const img = images.value.find(i => i.name === r.filename)
      if (img) {
        selectedId.value = img.id
        await selectAndShowImage(img)
      }
    }
  } catch { /* 静默：设备离线等情况不打断用户 */ }
}
```

### 步骤 3：执行后替换底图

`executeOcr`（当前 line 1313-1340）改为：

```ts
async function executeOcr() {
  const ids = [...deviceSelectedIds.value]
  if (ids.length === 0) { ElMessage.warning('请先在设备面板中勾选设备'); return }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('OCR 功能需要 pywebview 环境'); return }

  const p = params.ocr
  let region = null
  if (p.regionEnabled) {
    if (p.width <= 0 || p.height <= 0) {
      ElMessage.warning('请设置有效的识别区域')
      return
    }
    region = { x: p.x, y: p.y, w: p.width, h: p.height }
  }

  try {
    const results = await Promise.all(ids.map(device_id =>
      api.ocr_on_device(device_id, region)
    ))
    ocrResults.value = results.map(r => ({
      device_id: r.device_id,
      texts: (r.success && r.texts) ? r.texts : [],
      error: r.success ? null : (r.error || '未知错误'),
    }))

    // 底图替换：底图设备的识别截图设为当前显示图（结果叠加与之绝对对应）
    const baseResult = results.find(r => r.device_id === p.baseDeviceId)
    if (baseResult && baseResult.success && baseResult.image_base64) {
      await saveOcrBaseImage(baseResult)
    }

    nextTick(() => drawOcrResultOverlay())
  } catch (e) { ElMessage.error('OCR 失败: ' + String(e)) }
}

/** 保存 OCR 识别截图到图片库并设为当前显示图 */
async function saveOcrBaseImage(r: {
  image_base64: string; image_width: number | null; image_height: number | null
}) {
  const api = window.pywebview?.api
  if (!api) return
  const dev = devices.value.find(d => d.id === params.ocr.baseDeviceId)
  const tag = (dev?.name || params.ocr.baseDeviceId).slice(0, 8)
  const ts = new Date().toISOString().replace(/[:.]/g, '-').slice(0, 19)
  const filename = `ocr_${tag}_${ts}.jpg`
  const ok = await saveBase64Image(filename, r.image_base64)
  if (ok) {
    await refreshImageList()
    const img = images.value.find(i => i.name === filename)
    if (img) {
      selectedId.value = img.id
      await selectAndShowImage(img)
    }
  }
}
```

### 步骤 4：前端测试

`frontend/src/components/ImageModule.test.ts` 补充（先 Read 现有测试文件，参考「OCR 执行：向 ocr_on_device 透传勾选设备」测试的 `pushSelectedDevice()`/`mockOcrApi()` 模式；`ocr_on_device` 的 mock 返回值需加 `image_base64` 字段）：

```ts
  it('OCR 底图设备下拉存在且默认选中第一台勾选设备', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const ocrBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('OCR'))!
    await ocrBtn.trigger('click')
    await nextTick()
    expect(wrapper.text()).toContain('底图设备')
  })
```

（若组件中 `save_image`/`list_images`/`get_image_data` mock 不完整导致挂载报错，参照现有测试补全 mock。执行后底图替换的完整流程测试若因组件结构复杂无法驱动，说明原因并保留下拉存在性测试。）

### 步骤 5：构建 + 全部前端测试

运行：`cd frontend && npx vue-tsc --noEmit && npx vitest run`
预期：类型检查无错误，全部测试 PASS

### 步骤 6：Commit

```bash
git add frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts frontend/src/pywebview.d.ts
git commit -m "feat: OCR 圈选底图实时化（自动截图 + 识别原图替换底图）"
```

---

## 任务 6：全量验证与真机验收

- [ ] **步骤 1：Python 全量测试**

运行：`cd tests && python -m pytest -v`
预期：全部 PASS（含新增断言）

- [ ] **步骤 2：前端构建**

运行：`cd frontend && npx vue-tsc --noEmit && npm run build`
预期：类型检查通过，构建成功

- [ ] **步骤 3：真机验收（需用户配合）**

1. 部署任务 1 的新版 `autojs-server.js` 到 8t 并重启（用户操作）
2. Python 直连验证：`conn.ocr()` 返回含 `image_base64`（长度 > 1000）、`image_width=1080`、`image_height=2400`；base64 可解码为有效 JPEG（前 3 字节 `ff d8 ff`）
3. 桌面工具（用户运行 `python main.py`）：
   - 切换「OCR识别」→ 自动截图显示最新画面（底图设备 = 下拉所选）
   - 圈选区域执行 → 识别结果叠加框与底图（识别时刻截图）位置一致
   - 动态画面场景：结果与底图完全对应
4. 问题回退：任一步不符合预期，记录现象回到对应任务修复

- [ ] **步骤 4：最终 Commit（如有修复）**

---

## 自检记录

- **规格覆盖度**：设备端返回原图（任务 1）、Python 三层透传（任务 2/3/4）、前端底图下拉+自动截图+执行后替换（任务 5）、测试与验收（任务 2-6）——规格各节均有对应任务。
- **占位符扫描**：无 TODO/待定；每步含完整代码与命令。
- **类型一致性**：`image_base64`/`image_width`/`image_height` 在设备端响应、script_api 返回、MCP 返回、pywebview.d.ts 中命名一致；`params.ocr.baseDeviceId` 在模板、watch、executeOcr、saveOcrBaseImage 中命名一致；前端 `saveOcrBaseImage` 参数类型（image_base64/image_width/image_height）与 pywebview.d.ts 声明一致。
- **关键时序**：任务 1 步骤 1 强调 recycle 前取 w/h（避免 use-after-recycle 错误）。
