# 二值化重命名 + 新增 inRange 二值化 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** UI「二值化」重命名为「自适应阈值化」，新增对应 autox.js `images.inRange` 的真正二值化功能（颜色范围过滤 + 图片吸取颜色）。

**架构：** 后端 `ImageProcessAPI` 新增 `in_range_image(img_id, lower, upper, filename)`，用 `cv2.inRange` 实现；`_RootAPI` 转发；前端新增 `binary`（inRange）与 `adaptive`（原 adaptiveThreshold）两个功能入口，颜色支持 `el-color-picker` 与图片吸取两种输入。

**技术栈：** Python 3.13 / OpenCV (cv2) / Vue 3 + Element Plus / Vitest / pytest

**前置知识：** `app/image_process.py` 的 `_imread_unicode` 使用 `cv2.IMREAD_COLOR` 读取，读入的图片永远是 3 通道 BGR（灰度图也会被转成 3 通道），因此 `in_range_image` 无需额外的灰度转 BGR 步骤。

---

## 文件结构

| 文件 | 变更 | 职责 |
|------|------|------|
| `app/image_process.py` | 修改 | 新增 `_parse_color` + `in_range_image`；`adaptive_threshold` 默认文件名改 `_adaptive.png` |
| `main.py` | 修改 | `_RootAPI` 新增 `in_range_image` 转发 |
| `frontend/src/pywebview.d.ts` | 修改 | 新增 `in_range_image` 类型签名 |
| `frontend/src/components/ImageModule.vue` | 修改 | 功能栏、params、参数区（含吸取交互）、执行路由、文件名联动 |
| `tests/test_root_api.py` | 修改 | 新增 `TestInRangeImage`（从 `_RootAPI` 入口） |
| `tests/test_image_process.py` | 修改 | `test_adaptive_methods` 断言 `_binary` → `_adaptive` |
| `frontend/src/components/ImageModule.test.ts` | 修改 | mock 更新 + 新增二值化/自适应阈值化测试 |

---

### 任务 1：后端 in_range_image（TDD，从 _RootAPI 入口）

**文件：**
- 修改：`app/image_process.py`
- 修改：`main.py`
- 测试：`tests/test_root_api.py`

- [ ] **步骤 1：在 `tests/test_root_api.py` 编写失败测试**

文件顶部 import 增加：

```python
import cv2
import numpy as np
```

文件末尾新增：

```python
class TestInRangeImage:
    """in_range_image 二值化（颜色范围过滤，对应 autox.js images.inRange）"""

    @pytest.fixture
    def red_img(self, image_dir):
        """创建一张 10x10 纯红图片（BGR=(0,0,255)）"""
        img = np.zeros((10, 10, 3), dtype=np.uint8)
        img[:, :] = (0, 0, 255)
        path = os.path.join(image_dir, "red.png")
        cv2.imwrite(path, img)
        return "red.png"

    def _read_result(self, root_api, result):
        """读取结果图（二值图，灰度模式）"""
        dst = os.path.join(root_api._image._image_dir, result["filename"])
        return cv2.imread(dst, cv2.IMREAD_GRAYSCALE)

    def test_full_range_all_white(self, root_api, red_img):
        """全范围 #000000~#ffffff → 全部变白"""
        result = root_api.in_range_image(red_img, "#000000", "#ffffff")
        assert result["success"]
        assert "_binary" in result["filename"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_exact_red_range_white(self, root_api, red_img):
        """范围恰好等于纯红 → 全部变白"""
        result = root_api.in_range_image(red_img, "#ff0000", "#ff0000")
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_wrong_color_range_black(self, root_api, red_img):
        """范围不含红色（纯绿）→ 全部变黑"""
        result = root_api.in_range_image(red_img, "#00ff00", "#00ff00")
        assert result["success"]
        assert (self._read_result(root_api, result) == 0).all()

    def test_upper_below_lower(self, root_api, red_img):
        """上界 < 下界 → 明确报错"""
        result = root_api.in_range_image(red_img, "#ffffff", "#000000")
        assert not result["success"]
        assert "下界" in result["reason"]

    def test_invalid_color(self, root_api, red_img):
        """无效颜色格式 → 明确报错"""
        result = root_api.in_range_image(red_img, "abc", "#ffffff")
        assert not result["success"]
        assert "无效的颜色值" in result["reason"]

    def test_uppercase_hex_equivalent(self, root_api, red_img):
        """大小写混写 hex 与标准写法等价"""
        result = root_api.in_range_image(red_img, "#FF0000", "#FF0000")
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_custom_filename(self, root_api, red_img):
        """自定义 filename 透传"""
        result = root_api.in_range_image(red_img, "#000000", "#ffffff", filename="custom_binary.png")
        assert result["success"]
        assert result["filename"] == "custom_binary.png"
```

- [ ] **步骤 2：运行测试确认失败**

运行：`python -m pytest tests/test_root_api.py::TestInRangeImage -v`
预期：FAIL，`AttributeError: '_RootAPI' object has no attribute 'in_range_image'`

- [ ] **步骤 3：在 `app/image_process.py` 实现 `_parse_color` 与 `in_range_image`**

在 `_BINARY_TYPES` 定义（第 61 行）后新增：

```python
    @staticmethod
    def _parse_color(value: str) -> tuple[int, int, int] | None:
        """解析 "#RRGGBB"（不区分大小写、无 # 前缀也可）→ BGR 元组"""
        s = value.strip()
        if s.startswith("#"):
            s = s[1:]
        if len(s) != 6:
            return None
        try:
            r = int(s[0:2], 16)
            g = int(s[2:4], 16)
            b = int(s[4:6], 16)
        except ValueError:
            return None
        return (b, g, r)
```

文件末尾新增（`adaptive_threshold` 之后）：

```python
    def in_range_image(self, img_id: str, lower: str, upper: str,
                       filename: str | None = None) -> dict:
        """二值化: cv2.inRange(img, lower_bgr, upper_bgr)
        范围内的颜色变 255，范围外变 0（对应 autox.js images.inRange）"""
        try:
            fpath = self._get_image_path(img_id)
            img = _imread_unicode(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            lower_bgr = self._parse_color(lower)
            upper_bgr = self._parse_color(upper)
            if lower_bgr is None:
                return {"success": False, "reason": f"无效的颜色值: {lower}"}
            if upper_bgr is None:
                return {"success": False, "reason": f"无效的颜色值: {upper}"}
            if any(l > u for l, u in zip(lower_bgr, upper_bgr)):
                return {"success": False, "reason": "颜色下界必须小于等于上界"}
            result = cv2.inRange(img, lower_bgr, upper_bgr)
            name = filename if filename else f"{os.path.splitext(img_id)[0]}_binary.png"
            return self._save_result(name, result)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}
```

- [ ] **步骤 4：在 `main.py` `_RootAPI` 的 ImageProcessAPI 转发区（第 123 行 `adaptive_threshold` 后）新增转发**

```python
    def in_range_image(self, img_id: str, lower: str, upper: str,
                       filename: str | None = None) -> dict:
        return self._image_proc.in_range_image(img_id, lower, upper, filename=filename)
```

- [ ] **步骤 5：运行测试确认通过**

运行：`python -m pytest tests/test_root_api.py::TestInRangeImage -v`
预期：PASS，8 个用例全部通过

- [ ] **步骤 6：Commit**

```bash
git add app/image_process.py main.py tests/test_root_api.py
git commit -m "feat: 新增 inRange 二值化 API（cv2.inRange）"
```

---

### 任务 2：adaptive_threshold 默认文件名调整

**文件：**
- 修改：`app/image_process.py:152`
- 测试：`tests/test_image_process.py:140`

- [ ] **步骤 1：改测试断言为新期望**

`tests/test_image_process.py` 第 140 行 `assert "_binary" in result["filename"]` 改为：

```python
        assert "_adaptive" in result["filename"]
```

- [ ] **步骤 2：运行测试确认失败**

运行：`python -m pytest tests/test_image_process.py::TestThreshold::test_adaptive_methods -v`
预期：FAIL，断言 `_binary` 不再是文件名子串（当前实现仍是 `_binary.png`）

（若实际测试类名不同，运行 `python -m pytest tests/test_image_process.py -v` 找到 `test_adaptive_methods` 所在的完整路径再执行）

- [ ] **步骤 3：修改实现**

`app/image_process.py` 第 152 行：

```python
            name = filename if filename else f"{os.path.splitext(img_id)[0]}_binary.png"
```

改为：

```python
            name = filename if filename else f"{os.path.splitext(img_id)[0]}_adaptive.png"
```

- [ ] **步骤 4：运行测试确认通过**

运行：`python -m pytest tests/test_image_process.py -v`
预期：PASS

- [ ] **步骤 5：Commit**

```bash
git add app/image_process.py tests/test_image_process.py
git commit -m "refactor: 自适应阈值化默认文件名改 _adaptive，与二值化区分"
```

---

### 任务 3：前端类型声明与 UI 改造

**文件：**
- 修改：`frontend/src/pywebview.d.ts`
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：`pywebview.d.ts` 新增类型签名**

`adaptive_threshold` 声明（第 69-71 行）后新增：

```typescript
        in_range_image: (img_id: string, lower: string, upper: string, filename?: string) => Promise<{
          success: boolean; filename?: string; id?: string; reason?: string
        }>
```

- [ ] **步骤 2：功能栏数组调整（第 471-476 行）**

```ts
  { key: 'threshold', label: '阈值化', icon: '⬛' },
  { key: 'adaptive', label: '自适应阈值化', icon: '🔲' },
  { key: 'binary', label: '二值化', icon: '▣' },
```

（`binary` 条目从第 472 行原位置改为第 473 行新增位置，label/icon 变化）

- [ ] **步骤 3：params 结构调整（第 478-494 行）**

`binary` 条目（第 483 行）改为：

```ts
  adaptive: { adaptive_method: 'mean_c', threshold_type: 'binary', max_value: 255, block_size: 11, c_constant: 2, filename: '' },
  binary: { lower: '#000000', upper: '#ffffff', pickTarget: null, filename: '' },
```

- [ ] **步骤 4：参数区模板改造（第 246-276 行）**

原 `activeFn === 'binary'` 模板的 `v-if` 改为 `activeFn === 'adaptive'`（内容不变，注释同步改为自适应阈值化）；其后新增：

```html
            <!-- 二值化 images.inRange(img, lowerBound, upperBound) -->
            <template v-if="activeFn === 'binary'">
              <div class="param-group">
                <label class="param-label">颜色下界</label>
                <div class="color-input-row">
                  <el-color-picker v-model="params.binary.lower" size="small" />
                  <el-button size="small" @click="startPickColor('lower')">吸取下界</el-button>
                </div>
              </div>
              <div class="param-group">
                <label class="param-label">颜色上界</label>
                <div class="color-input-row">
                  <el-color-picker v-model="params.binary.upper" size="small" />
                  <el-button size="small" @click="startPickColor('upper')">吸取上界</el-button>
                </div>
              </div>
              <div v-if="params.binary.pickTarget" class="param-group">
                <label class="param-label">点击图片吸取{{ params.binary.pickTarget === 'lower' ? '下界' : '上界' }}颜色...</label>
              </div>
              <div class="param-group">
                <label class="param-label">说明：颜色范围内变白，范围外变黑</label>
              </div>
            </template>
```

- [ ] **步骤 5：updateSuggestedFilename 调整（第 535-537 行）**

```ts
  } else if (fn === 'adaptive' && selectedImage.value) {
    const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
    params.adaptive.filename = `${base}_adaptive.png`
  } else if (fn === 'binary' && selectedImage.value) {
    const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
    params.binary.filename = `${base}_binary.png`
  }
```

- [ ] **步骤 6：吸取交互逻辑（复用取色核心）**

`onMouseDown`（第 790-797 行）拖拽跳过条件扩展：

```ts
function onMouseDown(e: MouseEvent) {
  if (e.button !== 0) return
  // 取色模式不启动拖拽
  if (activeFn.value === 'color-picker') return
  // 二值化吸取模式不启动拖拽
  if (activeFn.value === 'binary' && params.binary.pickTarget) return
  isDragging.value = true
  dragStartPos.value = { x: e.clientX, y: e.clientY }
  dragStartPan.value = { ...panOffset.value }
}
```

`onMouseUp`（第 816-822 行）扩展：

```ts
function onMouseUp() {
  isDragging.value = false
  // 取色模式：鼠标抬起时采样
  if (activeFn.value === 'color-picker' && mouseOnImage.value) {
    createSample()
  } else if (activeFn.value === 'binary' && params.binary.pickTarget && mouseOnImage.value) {
    pickColorForBinary()
  }
}
```

`createSample` 函数后（第 640 行附近）新增两个函数：

```ts
function startPickColor(target: 'lower' | 'upper') {
  if (!selectedImage.value) { ElMessage.warning('请先选择一张图片'); return }
  params.binary.pickTarget = target
}

function pickColorForBinary() {
  if (!mouseOnImage.value || !sourceCanvas) return
  const { x, y } = cursorPixel.value
  if (x < 0 || y < 0 || x >= sourceCanvas.width || y >= sourceCanvas.height) return
  const ctx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
  const [r, g, b] = ctx.getImageData(x, y, 1, 1).data
  const hex = `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`.toLowerCase()
  const target = params.binary.pickTarget
  if (target === 'lower') params.binary.lower = hex
  else params.binary.upper = hex
  params.binary.pickTarget = null
  ElMessage.success(`已吸取${target === 'lower' ? '下界' : '上界'}颜色: ${hex}`)
}
```

（`startPickColor` 需在 `createSample` 之后、`selectedImage` 定义之前可用——组件 setup 中函数声明提升，位置无硬性要求，放在 `createSample` 后保持取色逻辑聚集）

- [ ] **步骤 7：执行路由与执行函数（第 1194-1202 行 switch、第 1255-1291 行 executeBinary）**

switch 中 `case 'binary': return executeBinary()` 改为两行：

```ts
    case 'adaptive': return executeAdaptiveThreshold()
    case 'binary': return executeInRange()
```

`executeBinary` 函数改名为 `executeAdaptiveThreshold`（内容中 `params.binary` → `params.adaptive`，提示文案「二值化」→「自适应阈值化」），并在其后新增：

```ts
async function executeInRange() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.binary
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    const fn = p.filename || undefined
    const result = await api.in_range_image(imgId, p.lower, p.upper, fn)
    if (result.success) {
      ElMessage.success('二值化成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '二值化失败')
    }
  } catch (e) { ElMessage.error('二值化失败: ' + String(e)) }
}
```

- [ ] **步骤 8：切换功能时清空吸取状态（watch(activeFn) 第 958-977 行）**

watch 回调开头新增：

```ts
  // 离开二值化 → 退出吸取模式
  params.binary.pickTarget = null
```

- [ ] **步骤 9：样式 `.color-input-row`**

样式表中（`<style>` 内）新增：

```css
.color-input-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
```

（若已有相同 flex 样式类可复用，则跳过此步骤）

- [ ] **步骤 10：Commit**

```bash
git add frontend/src/pywebview.d.ts frontend/src/components/ImageModule.vue
git commit -m "feat: UI 二值化改名自适应阈值化，新增 inRange 二值化（支持吸取颜色）"
```

---

### 任务 4：前端测试

**文件：**
- 修改：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：mock 更新（第 20-27 行）**

`binary_image: vi.fn()`（残留 mock，未被任何测试使用）替换为：

```ts
      adaptive_threshold: vi.fn(),
      in_range_image: vi.fn(),
```

- [ ] **步骤 2：新增测试用例（文件末尾新增 describe 块）**

```ts
describe('ImageModule - 二值化与自适应阈值化', () => {
  it('二值化按钮存在，点击后显示颜色参数与吸取按钮', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const binaryBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!
    expect(binaryBtn).toBeDefined()
    await binaryBtn.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('颜色下界')
    expect(wrapper.text()).toContain('颜色上界')
    expect(wrapper.text()).toContain('吸取下界')
    expect(wrapper.text()).toContain('吸取上界')
    expect(wrapper.text()).toContain('颜色范围内变白')
  })

  it('自适应阈值化按钮存在，点击后显示原二值化参数', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const adaptiveBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('自适应阈值化'))!
    expect(adaptiveBtn).toBeDefined()
    await adaptiveBtn.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('自适应方法')
    expect(wrapper.text()).toContain('块大小')
    expect(wrapper.text()).toContain('C 常数')
  })

  it('二值化执行：向 in_range_image 透传下界/上界颜色', async () => {
    const inRangeMock = vi.fn().mockResolvedValue({ success: true })
    ;(window as any).pywebview.api.in_range_image = inRangeMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    expect(inRangeMock).toHaveBeenCalledWith('1', '#000000', '#ffffff', undefined)
  })

  it('自适应阈值化执行：向 adaptive_threshold 透传原参数', async () => {
    const adaptiveMock = vi.fn().mockResolvedValue({ success: true })
    ;(window as any).pywebview.api.adaptive_threshold = adaptiveMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('自适应阈值化'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    expect(adaptiveMock).toHaveBeenCalledWith('1', 'mean_c', 'binary', 255, 11, 2, undefined)
  })

  it('点击吸取下界后出现提示', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await wrapper.findAll('button').find(b => b.text().includes('吸取下界'))!.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('点击图片吸取下界颜色')
  })
})
```

- [ ] **步骤 3：运行前端测试**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：PASS

（若吸取交互的像素读取相关断言在此步之后需要补充——jsdom 的 `getImageData` 不可用，本计划的吸取测试只覆盖到 UI 提示层；像素填充逻辑依赖手动验证，见任务 5 步骤 2）

- [ ] **步骤 4：类型检查与构建**

运行：`cd frontend && npm run build`
预期：vue-tsc 无类型错误，vite build 成功

- [ ] **步骤 5：Commit**

```bash
git add frontend/src/components/ImageModule.test.ts
git commit -m "test: 二值化/自适应阈值化前端测试"
```

---

### 任务 5：全量验证

- [ ] **步骤 1：后端全量测试**

运行：`python -m pytest tests/ -v`
预期：全部 PASS

- [ ] **步骤 2：前端全量测试 + 构建**

运行：`cd frontend && npm run test && npm run build`
预期：全部 PASS，构建成功

- [ ] **步骤 3：手动验证（需要运行中的设备）**

启动应用，在图片模块验证：
1. 「二值化」按钮 → 显示两个颜色选择器；默认 `#000000`~`#ffffff` 执行 → 生成全白图
2. 点「吸取下界」→ 预览图点击 → 下界颜色被填入（放大镜模式下像素即所点颜色）
3. 颜色范围不含图中颜色 → 输出全黑图
4. 上界 < 下界 → 报错提示
5. 「自适应阈值化」按钮 → 参数与旧二值化一致，执行成功，默认文件名 `_adaptive.png`

- [ ] **步骤 4：Commit（如有遗留未提交变更）**

```bash
git add -A
git commit -m "chore: 二值化功能收尾"
```

---

## 自检记录

- **规格覆盖度：** 规格第 1 节（image_process.py）→ 任务 1、2；第 2 节（main.py）→ 任务 1 步骤 4；第 3 节（pywebview.d.ts）→ 任务 3 步骤 1；第 4 节（UI 改造，含吸取交互）→ 任务 3 步骤 2-9；第 5 节（测试）→ 任务 1 步骤 1 + 任务 4；边界情况（未选图、无效颜色、上界<下界、文件名去重）→ 任务 1 测试覆盖 + 现有 `_unique_path` 机制。
- **占位符扫描：** 无 TODO/待定；所有步骤含完整代码。
- **类型一致性：** `in_range_image(img_id, lower, upper, filename)` 签名在 image_process.py / main.py / pywebview.d.ts / ImageModule.vue 四处一致；`params.binary` 新结构（lower/upper/pickTarget/filename）与 `params.adaptive` 旧结构在模板、执行函数、文件名联动中一致使用。
