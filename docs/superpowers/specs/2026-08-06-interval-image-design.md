# 色差二值化（images.interval）设计规格

## 概述

新增对应 autox.js `images.interval(img, color, interval)` 的色差二值化功能：以指定颜色为中心，每个通道 ±interval 为范围做二值化（范围内变 255，范围外变 0）。支持从图片吸取中心颜色，并带实时预览（复用二值化预览的像素处理管线）。

与 `images.inRange` 的关系：`interval(img, color, interval)` 等价于 `inRange(img, color - interval, color + interval)`（逐通道加减），但参数更简洁——只需一个中心颜色 + 一个容差值。

## 方案

独立按钮「色差二值化」（已批准），前后端完整实现 + 实时预览复用。

## 修改清单

### 1. app/image_process.py — 新增 interval_image

```python
def interval_image(self, img_id: str, color: str, interval: int,
                   filename: str | None = None) -> dict:
    """色差二值化: 以 color 为中心，每通道 ±interval 为范围 cv2.inRange
    (对应 autox.js images.interval)"""
```

处理流程：
1. `_get_image_path` → `_imread_unicode` 加载（恒 3 通道 BGR，无需灰度转换）
2. 复用 `_parse_color(color)` 解析中心色 → `(b, g, r)`；失败返回 `{"success": false, "reason": "无效的颜色值: {值}"}`
3. interval 校验：整数且 0-255，否则返回 `{"success": false, "reason": "无效的容差值: {值}"}`
4. 逐通道 clamp 计算范围：`lower = (max(0, b-i), max(0, g-i), max(0, r-i))`、`upper = (min(255, b+i), min(255, g+i), min(255, r+i))`
5. `cv2.inRange(img, lower_bgr, upper_bgr)` → 二值图
6. 默认文件名 `{原图名}_interval.png`，`_save_result` 保存；try/except (ValueError, FileNotFoundError) 模式与现有方法一致

### 2. main.py — _RootAPI 转发

```python
def interval_image(self, img_id: str, color: str, interval: int,
                   filename: str | None = None) -> dict:
    return self._image_proc.interval_image(img_id, color, interval, filename=filename)
```

### 3. frontend/src/pywebview.d.ts — 类型声明

```typescript
interval_image: (img_id: string, color: string, interval: number, filename?: string) => Promise<{
  success: boolean; filename?: string; id?: string; reason?: string
}>
```

### 4. frontend/src/utils/imageRange.ts — 新增 intervalToRange 纯函数

```ts
// 以 color 为中心、每通道 ±interval 的范围（clamp 到 0-255），与后端 clamp 逻辑一致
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

预览与执行共用此换算，保证前端预览与后端执行结果一致。

### 5. frontend/src/components/ImageModule.vue — UI 与预览扩展

**功能栏**：「二值化」之后新增：

```js
{ key: 'interval', label: '色差二值化', icon: '🎯' },
```

**params**：新增 `interval: { color: '#888888', interval_value: 16, pickTarget: null, filename: '' }`

**参数区**（activeFn === 'interval'）：中心颜色行（el-color-picker + 吸取中心色按钮）、容差参数（el-slider 0-255 拖动 + el-input-number 0-255 精确输入组合，同一 model `params.interval.interval_value`，默认 16）、说明文案「以中心颜色 ± 容差的范围变白，其余变黑」。

**吸取交互扩展**：现有 `pickTarget: 'lower' | 'upper'` 语义扩展为 `'lower' | 'upper' | 'color'`：
- interval 模式点「吸取中心色」→ `pickTarget = 'color'`
- `pickColorForBinary` 改为按 target 分派：`lower` → params.binary.lower、`upper` → params.binary.upper、`color` → params.interval.color（函数改名 `pickColorToParams`，提示文案区分「下界/上界/中心色」）
- `onMouseDown` 拖拽跳过条件扩展：`(activeFn === 'binary' && params.binary.pickTarget) || (activeFn === 'interval' && params.interval.pickTarget)`
- `onMouseUp` 取样分支条件同步扩展
- `watch(activeFn)` 清 pickTarget：同时清 `params.binary.pickTarget` 和 `params.interval.pickTarget`

**实时预览扩展**（复用现有管线）：
- 预览 canvas `v-if` 条件：`(activeFn === 'binary' || activeFn === 'interval') && selectedImage`
- `applyBinaryPreview` 按 activeFn 分派：
  - binary：parseHex(lower/upper)（现有逻辑）
  - interval：parseHex(color) + intervalToRange → lower/upper
  - 任一解析失败 → return
- `watch(activeFn)` 预览分支条件：`fn === 'binary' || fn === 'interval'`
- 颜色参数 watch：`[params.binary.lower, params.binary.upper, params.interval.color, params.interval.interval_value]`，binary 或 interval 模式时重算
- `buildSourceCanvas` onload 补算条件：`activeFn === 'binary' || activeFn === 'interval'`
- 离开 binary/interval 都清空预览（`clearBinaryPreview`）

**执行路由**：`case 'interval'` → `executeInterval()`：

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

**文件名联动**：`updateSuggestedFilename` 增加 `fn === 'interval'` → `{原图名}_interval.png`。

### 6. 测试

**后端** `tests/test_root_api.py` 新增 `TestIntervalImage`（从 `_RootAPI` 入口，复用 `red_img` fixture 或新建 fixture）：
- `color=#ff0000, interval=0` 纯红图 → 全白（精确匹配）
- `color=#ff0000, interval=0` 非纯红（如 #ff0100）→ 全黑
- `color=#ff0000, interval=16`，#ff0100 像素在范围 `[0xe0, 0xff]` 内 → 白；#00ff00 → 黑
- clamp 边界：`color=#000000, interval=16` 对 #000000 像素 → 白（范围 [0, 16]）
- 无效颜色 → `success: false`，reason 含「无效的颜色值」
- 无效容差（-1、256）→ `success: false`，reason 含「无效的容差值」
- 自定义 filename 透传、默认文件名含 `_interval`

**前端纯函数** `frontend/src/utils/imageRange.test.ts`：
- `intervalToRange` 换算正确：`#888888, 16` → lower `{r:0x78,g:0x78,b:0x78}`、upper `{r:0x98,g:0x98,b:0x98}`
- clamp：`#000000, 16` → lower 全 0；`#ffffff, 16` → upper 全 255

**前端组件** `frontend/src/components/ImageModule.test.ts`：
- 「色差二值化」按钮存在，点击后显示中心颜色、容差、吸取按钮
- interval 模式预览 canvas 显示、离开隐藏
- 执行透传：`interval_image('1', '#888888', 16, filename)`（文件名按建议名实际值断言，同二值化测试模式）

## 边界情况

- **预览与执行一致性**：前端 intervalToRange 与后端 clamp 逻辑逐通道一致（0-255 clamp），结果等价
- **吸取中心色**：与吸取上下界同一交互管线，填 params.interval.color 后经 watch 自动触发预览重算
- **pickTarget 清理**：切换功能时 binary 与 interval 的 pickTarget 都清理，防止吸取状态残留
- **无效容差**：后端明确报错；前端 slider + input-number 均限制 0-255，防 API 直接调用
- **大图性能**：预览复用现有逐像素管线（已实测可接受），无新增开销
