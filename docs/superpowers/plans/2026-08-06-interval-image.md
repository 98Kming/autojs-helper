# 色差二值化（images.interval）实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 新增对应 autox.js `images.interval(img, color, interval)` 的色差二值化功能：以中心颜色 ± 容差为范围做二值化，支持吸取中心色 + 实时预览（复用二值化预览管线）。

**架构：** 后端 `interval_image` 用 `cv2.inRange`（逐通道 ±interval 后 clamp 0-255）；前端新增 `intervalToRange` 纯函数（与后端 clamp 逻辑一致，预览与执行共用保证一致）；吸取管线 pickTarget 语义扩展支持 interval 中心色；实时预览 canvas 的 v-if/触发条件扩展为 binary/interval 两种模式。

**技术栈：** Python 3.13 / OpenCV / Vue 3 + Element Plus / Vitest / pytest

**提交策略：** 本项目采用"全部完成后统一提交"，所有任务跳过 commit 步骤。

---

## 文件结构

| 文件 | 变更 | 职责 |
|------|------|------|
| `app/image_process.py` | 修改 | 新增 `interval_image`（复用 `_parse_color`） |
| `main.py` | 修改 | `_RootAPI.interval_image` 转发 |
| `frontend/src/pywebview.d.ts` | 修改 | `interval_image` 类型签名 |
| `frontend/src/utils/imageRange.ts` | 修改 | 新增 `intervalToRange` 纯函数 |
| `frontend/src/utils/imageRange.test.ts` | 修改 | `intervalToRange` 单测 |
| `frontend/src/components/ImageModule.vue` | 修改 | 功能栏/params/参数区/吸取扩展/预览扩展/执行路由/文件名联动 |
| `tests/test_root_api.py` | 修改 | 新增 `TestIntervalImage` |
| `frontend/src/components/ImageModule.test.ts` | 修改 | interval 组件测试 |

---

### 任务 1：后端 interval_image（TDD，从 _RootAPI 入口）

**文件：**
- 修改：`app/image_process.py`
- 修改：`main.py`
- 修改：`frontend/src/pywebview.d.ts`
- 测试：`tests/test_root_api.py`

- [ ] **步骤 1：编写失败测试**

`tests/test_root_api.py` 文件末尾新增（`TestInRangeImage` 之后）：

```python
class TestIntervalImage:
    """interval_image 色差二值化（对应 autox.js images.interval）"""

    @pytest.fixture
    def red_img(self, image_dir):
        """纯红图片（BGR=(0,0,255)，hex #ff0000）"""
        img = np.zeros((10, 10, 3), dtype=np.uint8)
        img[:, :] = (0, 0, 255)
        path = os.path.join(image_dir, "red.png")
        cv2.imwrite(path, img)
        return "red.png"

    @pytest.fixture
    def black_img(self, image_dir):
        """纯黑图片（hex #000000）"""
        img = np.zeros((10, 10, 3), dtype=np.uint8)
        path = os.path.join(image_dir, "black.png")
        cv2.imwrite(path, img)
        return "black.png"

    def _read_result(self, root_api, result):
        dst = os.path.join(root_api._image._image_dir, result["filename"])
        return cv2.imread(dst, cv2.IMREAD_GRAYSCALE)

    def test_exact_color_white(self, root_api, red_img):
        """容差 0 精确匹配中心色 → 全白"""
        result = root_api.interval_image(red_img, "#ff0000", 0)
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_color_mismatch_black(self, root_api, red_img):
        """容差 0 时中心色不匹配（#ff0100 vs #ff0000）→ 全黑"""
        result = root_api.interval_image(red_img, "#ff0100", 0)
        assert result["success"]
        assert (self._read_result(root_api, result) == 0).all()

    def test_interval_covers_color(self, root_api, red_img):
        """容差 16 覆盖纯红（#ff0000 ∈ [#e00000, #ff1010]）→ 全白"""
        result = root_api.interval_image(red_img, "#ff0000", 16)
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_clamp_lower_boundary(self, root_api, black_img):
        """#000000 ± 16 下界 clamp 到 0，纯黑像素在范围内 → 全白"""
        result = root_api.interval_image(black_img, "#000000", 16)
        assert result["success"]
        assert (self._read_result(root_api, result) == 255).all()

    def test_invalid_color(self, root_api, red_img):
        """无效颜色 → 明确报错"""
        result = root_api.interval_image(red_img, "abc", 16)
        assert not result["success"]
        assert "无效的颜色值" in result["reason"]

    def test_invalid_interval(self, root_api, red_img):
        """容差越界（-1、256）→ 明确报错"""
        for bad in (-1, 256):
            result = root_api.interval_image(red_img, "#ff0000", bad)
            assert not result["success"]
            assert "无效的容差值" in result["reason"]

    def test_default_filename(self, root_api, red_img):
        """默认文件名含 _interval"""
        result = root_api.interval_image(red_img, "#ff0000", 16)
        assert result["success"]
        assert "_interval" in result["filename"]

    def test_custom_filename(self, root_api, red_img):
        """自定义 filename 透传"""
        result = root_api.interval_image(red_img, "#ff0000", 16, filename="custom_interval.png")
        assert result["success"]
        assert result["filename"] == "custom_interval.png"
```

- [ ] **步骤 2：运行测试确认失败**

运行：`python -m pytest tests/test_root_api.py::TestIntervalImage -v`
预期：FAIL，`AttributeError: '_RootAPI' object has no attribute 'interval_image'`

- [ ] **步骤 3：在 `app/image_process.py` 实现 `interval_image`**

`in_range_image` 方法之后新增：

```python
    def interval_image(self, img_id: str, color: str, interval: int,
                       filename: str | None = None) -> dict:
        """色差二值化: 以 color 为中心，每通道 ±interval 为范围 cv2.inRange
        (对应 autox.js images.interval)"""
        try:
            fpath = self._get_image_path(img_id)
            img = _imread_unicode(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            bgr = self._parse_color(color)
            if bgr is None:
                return {"success": False, "reason": f"无效的颜色值: {color}"}
            if not isinstance(interval, int) or interval < 0 or interval > 255:
                return {"success": False, "reason": f"无效的容差值: {interval}"}
            lower_bgr = tuple(max(0, c - interval) for c in bgr)
            upper_bgr = tuple(min(255, c + interval) for c in bgr)
            result = cv2.inRange(img, lower_bgr, upper_bgr)
            name = filename if filename else f"{os.path.splitext(img_id)[0]}_interval.png"
            return self._save_result(name, result)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}
```

- [ ] **步骤 4：`main.py` 新增转发**

`_RootAPI` 的 ImageProcessAPI 转发区（`in_range_image` 转发之后）新增：

```python
    def interval_image(self, img_id: str, color: str, interval: int,
                       filename: str | None = None) -> dict:
        return self._image_proc.interval_image(img_id, color, interval, filename=filename)
```

- [ ] **步骤 5：`pywebview.d.ts` 新增类型签名**

`in_range_image` 声明之后新增：

```typescript
        interval_image: (img_id: string, color: string, interval: number, filename?: string) => Promise<{
          success: boolean; filename?: string; id?: string; reason?: string
        }>
```

- [ ] **步骤 6：运行测试确认通过**

运行：`python -m pytest tests/test_root_api.py::TestIntervalImage -v`
预期：PASS，8 个用例全部通过

- [ ] **步骤 7：Commit（跳过——统一提交策略）**

---

### 任务 2：前端纯函数 intervalToRange（TDD）

**文件：**
- 修改：`frontend/src/utils/imageRange.ts`
- 测试：`frontend/src/utils/imageRange.test.ts`

- [ ] **步骤 1：编写失败测试**

`frontend/src/utils/imageRange.test.ts` 文件末尾新增：

```ts
describe('intervalToRange', () => {
  it('#888888 ± 16 → [0x78, 0x98]', () => {
    expect(intervalToRange({ r: 0x88, g: 0x88, b: 0x88 }, 16))
      .toEqual({ lower: { r: 0x78, g: 0x78, b: 0x78 }, upper: { r: 0x98, g: 0x98, b: 0x98 } })
  })

  it('下界 clamp 到 0', () => {
    expect(intervalToRange({ r: 0, g: 0, b: 0 }, 16))
      .toEqual({ lower: { r: 0, g: 0, b: 0 }, upper: { r: 16, g: 16, b: 16 } })
  })

  it('上界 clamp 到 255', () => {
    expect(intervalToRange({ r: 255, g: 255, b: 255 }, 16))
      .toEqual({ lower: { r: 239, g: 239, b: 239 }, upper: { r: 255, g: 255, b: 255 } })
  })
})
```

（import 行同步增加 `intervalToRange`）

- [ ] **步骤 2：运行测试确认失败**

运行：`cd frontend && npx vitest run src/utils/imageRange.test.ts`
预期：FAIL，`intervalToRange is not a function`

- [ ] **步骤 3：实现 `intervalToRange`**

`frontend/src/utils/imageRange.ts` 文件末尾新增：

```ts
// 以 color 为中心、每通道 ±interval 的范围（clamp 到 0-255）
// 与后端 interval_image 的 clamp 逻辑逐通道一致，保证预览与执行结果相同
export function intervalToRange(color: RGB, interval: number): { lower: RGB; upper: RGB } {
  const clamp = (v: number) => Math.max(0, Math.min(255, v))
  return {
    lower: {
      r: clamp(color.r - interval),
      g: clamp(color.g - interval),
      b: clamp(color.b - interval),
    },
    upper: {
      r: clamp(color.r + interval),
      g: clamp(color.g + interval),
      b: clamp(color.b + interval),
    },
  }
}
```

- [ ] **步骤 4：运行测试确认通过**

运行：`cd frontend && npx vitest run src/utils/imageRange.test.ts`
预期：PASS，10 个用例全部通过（原 7 + 新 3）

- [ ] **步骤 5：Commit（跳过——统一提交策略）**

---

### 任务 3：前端 UI 扩展（ImageModule.vue）

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：import 扩展**

现有 `import { parseHex, applyInRangeToPixelData } from '@/utils/imageRange'` 改为：

```ts
import { parseHex, applyInRangeToPixelData, intervalToRange, type RGB } from '@/utils/imageRange'
```

（RGB 类型用于 applyBinaryPreview 分派时的变量类型标注）

- [ ] **步骤 2：功能栏新增**

功能栏数组（`{ key: 'binary', label: '二值化', icon: '▣' }` 之后）新增：

```js
  { key: 'interval', label: '色差二值化', icon: '🎯' },
```

- [ ] **步骤 3：params 新增**

`params` 对象（`binary` 条目之后）新增：

```ts
  interval: { color: '#888888', interval_value: 16, pickTarget: null, filename: '' },
```

- [ ] **步骤 4：参数区模板新增**

`activeFn === 'binary'` 模板之后新增：

```html
            <!-- 色差二值化 images.interval(img, color, interval) -->
            <template v-if="activeFn === 'interval'">
              <div class="param-group">
                <label class="param-label">中心颜色</label>
                <div class="color-input-row">
                  <el-color-picker v-model="params.interval.color" size="small" />
                  <el-button size="small" @click="startPickColor('color')">吸取中心色</el-button>
                </div>
              </div>
              <div class="param-row">
                <div class="param-group" style="flex: 1;">
                  <label class="param-label">容差 {{ params.interval.interval_value }}</label>
                  <el-slider v-model="params.interval.interval_value" :min="0" :max="255" size="small" />
                </div>
                <div class="param-group" style="width: 110px;">
                  <label class="param-label">精确值</label>
                  <el-input-number v-model="params.interval.interval_value" :min="0" :max="255" size="small" controls-position="right" />
                </div>
              </div>
              <div v-if="params.interval.pickTarget" class="param-group">
                <label class="param-label">点击图片吸取中心色...</label>
              </div>
              <div class="param-group">
                <label class="param-label">说明：以中心颜色 ± 容差的范围变白，其余变黑</label>
              </div>
            </template>
```

- [ ] **步骤 5：预览 canvas v-if 条件扩展**

模板中预览 canvas 的 `v-if` 改为：

```html
        <canvas v-if="(activeFn === 'binary' || activeFn === 'interval') && selectedImage"
```

- [ ] **步骤 6：startPickColor 扩展**

现有 `startPickColor` 改为：

```ts
function startPickColor(target: 'lower' | 'upper' | 'color') {
  if (!selectedImage.value) { ElMessage.warning('请先选择一张图片'); return }
  if (activeFn.value === 'binary') {
    params.binary.pickTarget = target as 'lower' | 'upper'
  } else if (activeFn.value === 'interval') {
    params.interval.pickTarget = 'color'
  }
}
```

（binary 模板传 'lower'/'upper'，interval 模板传 'color'）

- [ ] **步骤 7：pickColorForBinary 改名 + 分派**

`pickColorForBinary` 改名 `pickColorToParams`，按 activeFn 分派（函数体改为）：

```ts
function pickColorToParams() {
  if (!mouseOnImage.value || !sourceCanvas) return
  const px = readPixel(cursorPixel.value.x, cursorPixel.value.y)
  if (!px) return
  let targetLabel = ''
  if (activeFn.value === 'binary') {
    const t = params.binary.pickTarget
    if (t === 'lower') params.binary.lower = px.hex
    else if (t === 'upper') params.binary.upper = px.hex
    params.binary.pickTarget = null
    targetLabel = t === 'lower' ? '下界' : '上界'
  } else if (activeFn.value === 'interval') {
    params.interval.color = px.hex
    params.interval.pickTarget = null
    targetLabel = '中心色'
  }
  ElMessage.success(`已吸取${targetLabel}颜色: ${px.hex}`)
}
```

（`readPixel` 已提取且自带越界检查返回 null，原 cursorPixel 边界检查由它覆盖；同步更新调用处 `onMouseUp` 中的函数名）

- [ ] **步骤 8：onMouseDown / onMouseUp 条件扩展**

`onMouseDown` 拖拽跳过条件：

```ts
function onMouseDown(e: MouseEvent) {
  if (e.button !== 0) return
  // 取色模式不启动拖拽
  if (activeFn.value === 'color-picker') return
  // 二值化/色差二值化吸取模式不启动拖拽
  if ((activeFn.value === 'binary' && params.binary.pickTarget)
    || (activeFn.value === 'interval' && params.interval.pickTarget)) return
  isDragging.value = true
  dragStartPos.value = { x: e.clientX, y: e.clientY }
  dragStartPan.value = { ...panOffset.value }
}
```

`onMouseUp` 取样分支：

```ts
function onMouseUp() {
  isDragging.value = false
  // 取色模式：鼠标抬起时采样
  if (activeFn.value === 'color-picker' && mouseOnImage.value) {
    createSample()
  } else if (mouseOnImage.value && (
    (activeFn.value === 'binary' && params.binary.pickTarget)
    || (activeFn.value === 'interval' && params.interval.pickTarget))) {
    pickColorToParams()
  }
}
```

- [ ] **步骤 9：watch(activeFn) 扩展**

- 清 pickTarget 处（`params.binary.pickTarget = null` 后）新增：`params.interval.pickTarget = null`
- 预览分支 `if (fn === 'binary')` 改为：

```ts
  if (fn === 'binary' || fn === 'interval') {
    nextTick(() => applyBinaryPreview())
  } else {
    clearBinaryPreview()
  }
```

- [ ] **步骤 10：applyBinaryPreview 分派**

函数开头与颜色解析部分改为：

```ts
function applyBinaryPreview() {
  if (activeFn.value !== 'binary' && activeFn.value !== 'interval') return
  if (!sourceCanvas) return
  const canvas = binaryPreviewCanvasRef.value
  if (!canvas) return
  let lower: RGB | null = null
  let upper: RGB | null = null
  if (activeFn.value === 'binary') {
    lower = parseHex(params.binary.lower)
    upper = parseHex(params.binary.upper)
  } else {
    const c = parseHex(params.interval.color)
    if (c) {
      const range = intervalToRange(c, params.interval.interval_value)
      lower = range.lower
      upper = range.upper
    }
  }
  if (!lower || !upper) return
  try {
    const srcCtx = sourceCanvas.getContext('2d', { willReadFrequently: true })!
    const imgData = srcCtx.getImageData(0, 0, sourceCanvas.width, sourceCanvas.height)
    applyInRangeToPixelData(imgData.data, lower, upper)
    canvas.width = sourceCanvas.width
    canvas.height = sourceCanvas.height
    canvas.getContext('2d')!.putImageData(imgData, 0, 0)
  } catch (e) {
    // jsdom 测试环境不支持 getImageData，捕获并告警；生产环境正常
    console.warn('二值化预览失败', e)
  }
}
```

（其余部分不变：canvas 尺寸/putImageData/try-catch）

- [ ] **步骤 11：颜色参数 watch 扩展**

```ts
// 二值化/色差二值化参数变更 → 重算实时预览
watch(() => [params.binary.lower, params.binary.upper,
             params.interval.color, params.interval.interval_value], () => {
  if (activeFn.value === 'binary' || activeFn.value === 'interval') {
    applyBinaryPreview()
  }
})
```

- [ ] **步骤 12：buildSourceCanvas onload 补算条件扩展**

```ts
    if (activeFn.value === 'binary' || activeFn.value === 'interval') {
      applyBinaryPreview()
    }
```

- [ ] **步骤 13：updateSuggestedFilename 新增 interval 分支**

`fn === 'binary'` 分支之后新增：

```ts
  } else if (fn === 'interval' && selectedImage.value) {
    const base = selectedImage.value.name.replace(/\.(png|jpg|jpeg|bmp|gif|webp)$/i, '')
    params.interval.filename = `${base}_interval.png`
  }
```

- [ ] **步骤 14：执行路由 + executeInterval**

`executeByFunction` switch 新增 `case 'interval': return executeInterval()`；`executeInRange` 之后新增：

```ts
async function executeInterval() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.interval
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    const fn = p.filename || undefined
    const result = await api.interval_image(imgId, p.color, p.interval_value, fn)
    if (result.success) {
      ElMessage.success('色差二值化成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '色差二值化失败')
    }
  } catch (e) { ElMessage.error('色差二值化失败: ' + String(e)) }
}
```

- [ ] **步骤 15：验证构建与既有测试**

运行：`cd frontend && npm run build && npx vitest run src/components/ImageModule.test.ts src/utils/imageRange.test.ts`
预期：vue-tsc 无类型错误；既有 23 个组件测试 + 10 个纯函数测试全部通过

- [ ] **步骤 16：Commit（跳过——统一提交策略）**

---

### 任务 4：组件测试（interval 功能）

**文件：**
- 修改：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：mock 更新**

`beforeEach` 的 pywebview mock 中（`in_range_image: vi.fn()` 后）新增：

```ts
      interval_image: vi.fn(),
```

- [ ] **步骤 2：新增测试用例（文件末尾新增 describe 块）**

```ts
describe('ImageModule - 色差二值化', () => {
  it('按钮存在，点击后显示颜色/容差参数与吸取按钮', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const intervalBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('色差二值化'))!
    expect(intervalBtn).toBeDefined()
    await intervalBtn.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('中心颜色')
    expect(wrapper.text()).toContain('容差')
    expect(wrapper.text()).toContain('吸取中心色')
    expect(wrapper.text()).toContain('以中心颜色')
  })

  it('色差二值化模式显示实时预览 canvas，离开隐藏', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('色差二值化'))!.trigger('click')
    await nextTick()
    await nextTick()
    expect(wrapper.find('.binary-preview').exists()).toBe(true)

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('阈值化'))!.trigger('click')
    await nextTick()
    expect(wrapper.find('.binary-preview').exists()).toBe(false)
  })

  it('执行：向 interval_image 透传中心色与容差', async () => {
    const intervalMock = vi.fn().mockResolvedValue({ success: true })
    ;(window as any).pywebview.api.interval_image = intervalMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('色差二值化'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    expect(intervalMock).toHaveBeenCalledWith('1', '#888888', 16, 'a_interval.png')
  })
})
```

（执行透传的文件名断言与二值化测试模式一致：组件挂载后自动选中第一张图 a.png，updateSuggestedFilename 生成建议名 `a_interval.png`）

- [ ] **步骤 3：运行组件测试确认通过**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：PASS，26 个用例全部通过（原 23 + 新 3）

- [ ] **步骤 4：Commit（跳过——统一提交策略）**

---

### 任务 5：全量验证

- [ ] **步骤 1：后端全量测试**

运行：`python -m pytest tests/ -q`
预期：全部 PASS（原 152 + 新 8 = 160）

- [ ] **步骤 2：前端全量测试 + 构建**

运行：`cd frontend && npm run test && npm run build`
预期：全部 PASS（imageRange 10 + ImageModule 26 = 36），vue-tsc 无类型错误

- [ ] **步骤 3：手动验证清单（需要用户操作）**

启动应用后验证：
1. 选图 → 色差二值化 → 预览区立即显示结果（默认 #888888 ± 16）
2. 拖动容差 slider / 输入精确值 → 预览实时更新；吸取中心色 → 预览更新
3. 缩放/平移时预览跟随不错位；离开功能恢复原图
4. 执行按钮 → 生成 `_interval.png`,与预览结果一致
5. 二值化（inRange）功能回归:预览、吸取、执行仍正常

- [ ] **步骤 4：Commit（如全部完成后统一提交）**

```bash
git add -A
git commit -m "feat: 新增色差二值化（images.interval，中心色±容差，支持吸取与实时预览）"
```

---

## 自检记录

- **规格覆盖度：** 规格第 1 节（后端 interval_image）→ 任务 1；第 2 节（main.py 转发）→ 任务 1 步骤 4；第 3 节（pywebview.d.ts）→ 任务 1 步骤 5；第 4 节（intervalToRange）→ 任务 2；第 5 节（UI/吸取扩展/预览扩展/执行/文件名）→ 任务 3；第 6 节（后端/纯函数/组件测试）→ 任务 1、2、4。
- **占位符扫描：** 无 TODO/待定；所有步骤含完整代码。
- **类型一致性：** `interval_image(img_id, color, interval, filename)` 签名在 image_process.py / main.py / pywebview.d.ts / executeInterval 四处一致；`intervalToRange` 返回 `{ lower: RGB, upper: RGB }` 在纯函数、applyBinaryPreview、测试中一致；`pickTarget` 值域 `'lower' | 'upper' | 'color'` 在 startPickColor/pickColorToParams/onMouseDown/onMouseUp 一致；`params.interval` 字段（color/interval_value/pickTarget/filename）在参数区、执行函数、watch、updateSuggestedFilename 一致。
