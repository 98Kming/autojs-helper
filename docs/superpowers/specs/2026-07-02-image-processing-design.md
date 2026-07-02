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
  "region": [x, y, w, h]           // 可选搜索区域（数组格式，AutoJS API 要求）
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
- 注意：`options.region` 必须传数组 `[x, y, w, h]`，传对象会报 Invalid region

### 3. app/image_process.py — 新增 ImageProcessAPI

```python
def _imread_unicode(path: str) -> np.ndarray | None:
    """用 Python open（支持 Unicode 路径）代替 cv2.imread
    cv2.imread 在 Windows+Python 3.13 UTF-8 模式下，
    ANSI API 会把中文路径通过 CP936 重编码，导致文件名乱码。"""

def _imwrite_unicode(path: str, img: np.ndarray) -> bool:
    """用 Python open 代替 cv2.imwrite，同上原因"""

class ImageProcessAPI:
    def __init__(self, image_api: ImageAPI):
        self.image_api = image_api  # 复用图片目录和 _unique_path

    def crop_image(self, img_id: str, x: int, y: int, w: int, h: int,
                   filename: str | None = None) -> dict:
        """裁剪: 数组切片 img[y:y+h, x:x+w]"""

    def grayscale_image(self, img_id: str, filename: str | None = None) -> dict:
        """灰度化: cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)"""

    def threshold_image(self, img_id: str, type: str, thresh: int, maxval: int,
                        filename: str | None = None) -> dict:
        """阈值化: cv2.threshold(img, thresh, maxval, type)"""

    def adaptive_threshold(self, img_id: str, method: str, type: str,
                           maxval: int, block: int, c: int,
                           filename: str | None = None) -> dict:
        """自适应阈值: cv2.adaptiveThreshold(img, maxval, method, type, block, c)"""
```

各方法通用流程：
1. `image_api._get_image_path(img_id)` 获取图片路径
2. `_imread_unicode(path)` 加载图片（Python open + cv2.imdecode，兼容中文路径）
3. 执行处理逻辑
4. `_imwrite_unicode(path, result)` 保存（cv2.imencode + Python open）
5. 返回 `{"success": true, "filename": "xxx.png"}`

**文件名规则：**

| 功能 | 默认文件名格式 | 示例 |
|------|---------------|------|
| 裁剪 | `_{x1}_{y1}_{x2}_{y2}.png` | `_10_20_110_100.png` |
| 灰度化 | `{原文件名}_gray.png` | `screenshot_001_gray.png` |
| 阈值化 | `{原文件名}_threshold.png` | `screenshot_001_threshold.png` |
| 二值化 | `{原文件名}_binary.png` | `screenshot_001_binary.png` |

所有方法支持可选 `filename` 参数，传值时使用自定义文件名代替默认规则。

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
def crop_image(self, img_id, x, y, w, h, filename=None): → ImageProcessAPI.crop_image()
def grayscale_image(self, img_id, filename=None):         → ImageProcessAPI.grayscale_image()
def threshold_image(self, img_id, type, thresh, maxval, filename=None): → ImageProcessAPI.threshold_image()
def adaptive_threshold(self, img_id, method, type, maxval, block, c, filename=None): → ImageProcessAPI.adaptive_threshold()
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
    case 'recognize':   return executeFindImage()
  }
}
```

**裁剪交互 — 预览区拖拽选框 + 参数双向同步：**

- 在预览区 `activeFn === 'crop'` 时叠加一个 canvas 覆盖层（z-index: 5, cursor: crosshair）
- 裁剪 canvas 拦截鼠标事件，不影响缩放滚轮但禁用拖拽平移
- mousedown → 记录起始坐标（考虑 scale + translate 转换到图片坐标）
- mousemove → 实时绘制选区（半透明遮罩 + 亮框），同时保持放大镜功能
- mouseup → 计算 {x, y, w, h} → 回填到 el-input-number
- el-input-number 变更 → watch → 重绘裁剪框 + 更新文件名
- 缩放/平移时裁剪框跟随变换

**文件名参数联动：**
- 切换功能时自动生成建议文件名填入输入框（裁剪 → `_{x}_{y}_{x2}_{y2}.png`，灰度化/阈值化/二值化 → `{原图名}_gray/threshold/binary.png`）
- 用户手动编辑后停止自动更新（`filenameCustomized` 标记）
- 执行时传 `params.*.filename` 到后端，后端支持可选 `filename` 参数

**通用执行函数模式 (crop/grayscale/threshold/binary)：**
1. 检查是否选中了图片
2. 收集参数 + 自定义文件名
3. 调对应 API（传 filename）
4. 失败 → ElMessage.error
5. 成功 → ElMessage.success → refreshImageList() → 选中新图片

**executeFindImage() — 识图执行与结果展示：**
1. 检查是否选中了图片作为模板，是否勾选了设备
2. 调 `api.find_image_on_device(img_id, threshold, region)`
3. 结果不弹窗，写入 `recognizeResults` 响应式状态
4. 功能栏 params-area 下方内联渲染匹配列表（设备名、序号、坐标、相似度）
5. 点击执行时传 `{x, y, w, h}` 对象，设备端转数组 `[x, y, w, h]` 再传入 matchTemplate
6. 支持限定搜索区域折叠面板，折叠时 region 传 null
7. 切换功能/切换图片时自动清空结果

## 边界情况

- 未选中图片：前端提示"请先选择图片"
- 裁剪区域超出边界：后端返回错误，前端提示
- 未勾选设备（识图）：提示"请先选择设备"
- 多设备识图：遍历设备，返回每个设备的结果
- 设备不兼容 matchTemplate：后端捕获异常，返回错误信息
- 同名文件：ImageAPI._unique_path 自动去重
- OpenCV 不支持处理的格式：加载失败时返回明确错误
