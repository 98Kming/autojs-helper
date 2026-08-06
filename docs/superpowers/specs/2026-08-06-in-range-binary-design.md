# 二值化重命名 + 新增 inRange 二值化设计规格

## 概述

当前 UI 的「二值化」按钮实际实现的是自适应阈值化（`cv2.adaptiveThreshold`，对应 autox.js `images.adaptiveThreshold`），命名不准确。本次改动：

1. 「二值化」重命名为「自适应阈值化」，功能与参数不变
2. 新增真正的「二值化」功能，对应 autox.js `images.inRange(img, lowerBound, upperBound)`（颜色范围过滤：范围内的颜色变 255，范围外变 0）
3. 二值化的颜色参数支持从图片上吸取（复用现有取色逻辑）

最终与 autox.js API 一一对应：`images.threshold` → 阈值化、`images.adaptiveThreshold` → 自适应阈值化、`images.inRange` → 二值化。

## 方案选择

采用独立按钮方案（方案 A）而非并入「阈值化」下拉：inRange 是颜色范围过滤（非灰度阈值），与 Trunc/ToZero/Otsu 语义不同，独立按钮语义清晰、参数区逻辑简单。

## 修改清单

### 1. app/image_process.py — 新增 in_range_image + 文件名调整

```python
def in_range_image(self, img_id: str, lower: str, upper: str,
                   filename: str | None = None) -> dict:
    """二值化: cv2.inRange(img, lower_bgr, upper_bgr)
    lower/upper 为 hex 颜色 "#RRGGBB"（不区分大小写）"""
```

处理流程：
1. `_get_image_path(img_id)` → `_imread_unicode(path)` 加载（`cv2.IMREAD_COLOR` 恒返回 3 通道 BGR，灰度图也会被转成 3 通道，无需额外灰度转换步骤）
3. `_parse_color(hex_str)` 解析 hex → `(B, G, R)` 元组（OpenCV BGR 顺序），格式无效返回 `{"success": false, "reason": "无效的颜色值: {值}"}`
4. 校验下界逐通道 ≤ 上界，否则返回 `{"success": false, "reason": "颜色下界必须小于等于上界"}`（用户手动选色容易选反，结果全黑难排查）
5. `cv2.inRange(img, lower_bgr, upper_bgr)` → 二值图（范围内 255，范围外 0）
6. 默认文件名 `{原图名}_binary.png`，保存与现有方法共用 `_save_result`

**连带调整**：`adaptive_threshold` 默认文件名从 `{原图名}_binary.png` 改为 `{原图名}_adaptive.png`（语义对齐，避免两个功能默认文件名混淆）。`tests/test_image_process.py` 中 `test_adaptive_methods` 的 `"_binary" in result["filename"]` 断言同步改为 `"_adaptive"`。

### 2. main.py — _RootAPI 转发

```python
def in_range_image(self, img_id: str, lower: str, upper: str,
                   filename: str | None = None) -> dict:
    return self._image_proc.in_range_image(img_id, lower, upper, filename=filename)
```

### 3. frontend/src/pywebview.d.ts — 类型声明

```typescript
in_range_image: (img_id: string, lower: string, upper: string, filename?: string) => Promise<{
  success: boolean; filename?: string; id?: string; reason?: string
}>
```

### 4. frontend/src/components/ImageModule.vue — UI 改造

**功能栏**（key 为内部标识，label 为按钮文字）：

```js
{ key: 'threshold', label: '阈值化',     icon: '⬛' },  // 不变
{ key: 'adaptive',  label: '自适应阈值化', icon: '🔲' }, // 原 binary，参数不变
{ key: 'binary',    label: '二值化',     icon: '▣' },  // 新增，inRange
```

**params**：原 `params.binary`（adaptiveThreshold 参数：adaptive_method/threshold_type/max_value/block_size/c_constant）重命名为 `params.adaptive`；新增：

```js
binary: { lower: '#000000', upper: '#ffffff', pickTarget: null, filename: '' }
```

`pickTarget: 'lower' | 'upper' | null` 为吸取模式标记（非持久参数）。

**binary 参数区**：两个颜色行，每行一个 `el-color-picker`（Element Plus 内置，输出小写 `#RRGGBB`）+「吸取下界/吸取上界」按钮，提示文案「颜色范围内变白，范围外变黑」。

**吸取交互**（复用现有取色逻辑）：
- 点「吸取下界」→ `pickTarget = 'lower'`，参数区显示提示「点击图片吸取颜色」
- 预览区点击图片（`onMouseUp` 中）：`activeFn === 'binary' && pickTarget` 时，复用 `cursorPixel` + `sourceCanvas` 读像素 RGB → 转小写 hex → 填入 `params.binary.lower/upper` → 退出吸取模式（`pickTarget = null`）；不创建 samples 记录
- 吸取期间预览区显示视觉提示（沿用取色模式的光标/提示风格）
- 现有 color-picker 功能的 samples 逻辑不动

**执行路由与文件名联动**：
- `executeByFunction`：`case 'adaptive'` → `executeAdaptiveThreshold()`（原 `executeBinary` 改名，API 调用不变：`api.adaptive_threshold(...)`）；`case 'binary'` → `executeInRange()` → `api.in_range_image(imgId, p.lower, p.upper, fn)`
- `updateSuggestedFilename`：`adaptive → {原图名}_adaptive.png`、`binary → {原图名}_binary.png`
- 成功/失败提示沿用现有模式（ElMessage + refreshImageList + 选中新图）

### 5. 测试 — 从 _RootAPI 入口打

按项目 CLAUDE.md 规则，新增测试写入 `tests/test_root_api.py`（从 `_RootAPI` 打进去），复用现有 `root_api` fixture：

- 全范围 `#000000`~`#ffffff` → `success: true`，文件名含 `_binary`，输出文件存在
- 已知颜色图（纯红 `#ff0000`）：范围 `#ff0000`~`#ff0000` → 输出全白；范围 `#00ff00`~`#00ff00` → 输出全黑
- 上界 < 下界 → `success: false`，reason 含「下界」
- 无效颜色格式 → `success: false`，reason 含「无效的颜色值」
- 参数透传：自定义 filename、大小写混写 hex（`#FF0000`）等价处理

## 边界情况

- 未选中图片：前端提示「请先选择一张图片」（沿用现有模式）
- 灰度图/透明通道图：`_imread_unicode` 的 `cv2.IMREAD_COLOR` 统一转 3 通道 BGR，结果一致
- 吸取颜色依赖放大镜开启：`mouseOnImage` 仅在放大镜追踪时置位，放大镜关闭时吸取无反应（与取色功能同样的既有限制）
- 上界 < 下界：后端返回明确错误，前端 ElMessage 展示
- 无效颜色：后端返回明确错误（前端 el-color-picker 正常输出合法 hex，主要防 API 直接调用）
- 默认文件名冲突：`_unique_path` 自动去重（沿用现有机制）
