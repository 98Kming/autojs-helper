# 图像处理功能设计规格

## 概述

为 autojs-helper 实现剩余 5 个图像处理功能：裁剪、灰度化、阈值化、二值化（Python 后端 + OpenCV 处理），识图（AutoJS 设备端处理）。

- 裁剪/灰度化/阈值化/二值化处理结果另存为新图片，出现在图片列表中
- 识图不保存图片，只返回匹配坐标和相似度

## 处理端选择

| 功能 | 处理端 | 依赖 |
|------|--------|------|
| 裁剪 | Python 后端 | OpenCV (cv2) |
| 灰度化 | Python 后端 | OpenCV (cv2) |
| 阈值化 | Python 后端 | OpenCV (cv2) |
| 二值化 (自适应阈值) | Python 后端 | OpenCV (cv2) |
| 识图 (模板匹配) | AutoJS 设备端 | `images.matchTemplate` |

## 修改清单

### 1. pyproject.toml — 新增 OpenCV 依赖

添加 `opencv-python` 到项目依赖。

### 2. autojs-server.js — 新增 /find-image 端点

```
POST /find-image
Content-Type: application/json

请求体:
{
  "image": "<base64>",              // 模板图片 base64
  "threshold": 0.7,                 // 匹配阈值 (0~1)
  "region": {"x":0, "y":0, "w":100, "h":100}  // 可选搜索区域
}

处理流程:
  1. images.fromBase64(image) 解码模板图
  2. let screen = captureScreen()
  3. let result = images.matchTemplate(screen, template, { threshold, region })
  4. result.matches 数组 → [{ point: {x, y}, similarity }]

响应:
  { "success": true, "matches": [{"x":100, "y":200, "similarity":0.95}], "matchCount": 1 }
  或
  { "success": false, "error": "..." }
```

- 注册到 `route()` 函数，与 `/screenshot` 同级
- 使用 `images.matchTemplate` 而非 `findImage`，返回多个匹配点

### 3. app/image_process.py — 新增 ImageProcessAPI

```python
class ImageProcessAPI:
    def __init__(self, image_api: ImageAPI):
        self.image_api = image_api  # 复用图片目录和 _unique_path

    def crop_image(self, img_id: str, x: int, y: int, w: int, h: int) -> dict:
        """裁剪: 数组切片 img[y:y+h, x:x+w]"""

    def grayscale_image(self, img_id: str) -> dict:
        """灰度化: cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)"""

    def threshold_image(self, img_id: str, type: str, thresh: int, maxval: int) -> dict:
        """阈值化: cv2.threshold(img, thresh, maxval, type)"""

    def adaptive_threshold(self, img_id: str, method: str, type: str,
                           maxval: int, block: int, c: int) -> dict:
        """自适应阈值: cv2.adaptiveThreshold(img, maxval, method, type, block, c)"""
```

各方法通用流程：
1. `image_api._get_image_path(img_id)` 获取图片路径
2. `cv2.imread(str(path))` 加载图片
3. 执行处理逻辑
4. `cv2.imwrite(str(new_path), result)` 保存到图片目录
5. 返回 `{"success": true, "filename": "xxx.png"}`

**文件名规则：**

| 功能 | 文件名格式 | 示例 |
|------|-----------|------|
| 裁剪 | `{x1}_{y1}_{x2}_{y2}.png` | `10_20_110_100.png` |
| 灰度化 | `{原文件名}_gray.png` | `screenshot_001_gray.png` |
| 阈值化 | `{原文件名}_threshold.png` | `screenshot_001_threshold.png` |
| 二值化 | `{原文件名}_binary.png` | `screenshot_001_binary.png` |

**OpenCV 参数映射：**

阈值化 type（UI → OpenCV）：
```
THRESH_BINARY       → cv2.THRESH_BINARY
THRESH_BINARY_INV   → cv2.THRESH_BINARY_INV
THRESH_TRUNC        → cv2.THRESH_TRUNC
THRESH_TOZERO       → cv2.THRESH_TOZERO
THRESH_TOZERO_INV   → cv2.THRESH_TOZERO_INV
OTSU                → cv2.THRESH_BINARY | cv2.THRESH_OTSU
TRIANGLE            → cv2.THRESH_BINARY | cv2.THRESH_TRIANGLE
```

二值化 method（UI → OpenCV）：
```
ADAPTIVE_MEAN    → cv2.ADAPTIVE_THRESH_MEAN_C
ADAPTIVE_GAUSSIAN → cv2.ADAPTIVE_THRESH_GAUSSIAN_C
```

二值化 type：
```
BINARY      → cv2.THRESH_BINARY
BINARY_INV  → cv2.THRESH_BINARY_INV
```

**边界检查：**
- 图片加载失败 → `{"success": false, "reason": "图片加载失败"}`
- 裁剪区域超出边界 → `{"success": false, "reason": "裁剪区域超出图片边界"}`
- img_id 不存在 → `{"success": false, "reason": "图片不存在"}`
- 无效参数（宽/高 <= 0） → `{"success": false, "reason": "无效参数"}`

### 4. app/connection.py — DeviceConnection 新增 find_image()

```python
def find_image(self, template_base64: str, threshold: float = 0.7,
               region: dict | None = None, timeout: float = 30.0) -> dict:
    """POST /find-image → 返回匹配结果"""
```

- 发送 JSON 到设备
- 解析响应中的 `matches` 数组

### 5. app/script_api.py — ScriptAPI 新增 find_image_on_device()

```python
def find_image_on_device(self, device_id: str, img_id: str,
                          threshold: float = 0.7,
                          region: dict | None = None) -> dict:
    """加载本地图片 → base64 → 发送到设备匹配 → 返回结果"""
```

- 通过 ImageAPI 获取图片路径
- 读取文件转 base64
- 调 DeviceConnection.find_image()
- 返回 `{"device_id", "success", "matches", "matchCount", "error"}`

### 6. main.py — RootAPI 新增转发

新增 5 个方法到 `_RootAPI`：
```python
def crop_image(self, img_id, x, y, w, h):       → ImageProcessAPI.crop_image()
def grayscale_image(self, img_id):               → ImageProcessAPI.grayscale_image()
def threshold_image(self, img_id, type, thresh, maxval): → ImageProcessAPI.threshold_image()
def adaptive_threshold(self, img_id, method, type, maxval, block, c): → ImageProcessAPI.adaptive_threshold()
def find_image_on_device(self, device_id, img_id, threshold, region): → ScriptAPI.find_image_on_device()
```

### 7. frontend/src/pywebview.d.ts — 类型声明

新增 5 个 API 的类型签名，与后端返回值一致。

### 8. frontend/src/components/ImageModule.vue — 执行路由改造

**核心改动：执行按钮路由**

当前 Execute 按钮固定调用 `executeScreenshot()`，改造为根据 `activeFn` 路由：

```typescript
async function executeByFunction() {
  switch (activeFn.value) {
    case 'screenshot':  return executeScreenshot()
    case 'crop':        return executeCrop()
    case 'grayscale':   return executeGrayscale()
    case 'threshold':   return executeThreshold()
    case 'binary':      return executeBinary()
    case 'findImage':   return executeFindImage()
  }
}
```

**裁剪交互 — 预览区拖拽选框 + 参数双向同步：**

- 在预览区 `activeFn === 'crop'` 时叠加一个 canvas 覆盖层
- mousedown → 记录起始坐标（转换为图片坐标，考虑 scale + translate）
- mousemove → 实时绘制选区（半透明遮罩 + 亮框）
- mouseup → 计算 {x, y, w, h} → 回填到 el-input-number
- 裁剪模式下禁用平移拖拽（缩放手势保留）
- el-input-number 变更 → watch → 重绘 canvas 裁剪框

**通用执行函数模式 (crop/grayscale/threshold/binary)：**
1. 检查是否选中了图片（有 `currentImage`）
2. 收集参数（从 reactive 状态读取）
3. 调对应 API
4. 失败 → ElMessage.error
5. 成功 → ElMessage.success → refreshImageList() → 选中新图片

**executeFindImage() — 识图执行：**
1. 检查是否选中了图片作为模板
2. 检查是否有已勾选的设备
3. 调 api.find_image_on_device(img_id, threshold, region)
4. 返回匹配坐标 → ElMessageBox 弹窗显示匹配列表
5. 可选：在预览区标注匹配位置

## 边界情况

- 未选中图片：前端提示"请先选择图片"
- 裁剪区域超出边界：后端返回错误，前端提示
- 未勾选设备（识图）：提示"请先选择设备"
- 多设备识图：遍历设备，返回每个设备的结果
- 设备不兼容 matchTemplate：后端捕获异常，返回错误信息
- 同名文件：ImageAPI._unique_path 自动去重
- OpenCV 不支持处理的格式：加载失败时返回明确错误
