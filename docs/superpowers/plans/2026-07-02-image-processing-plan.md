# 图像处理功能实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 为 autojs-helper 实现剩余 5 个图像处理功能：裁剪、灰度化、阈值化、二值化（Python 后端 + OpenCV），识图（设备端 images.matchTemplate）

**架构：** 4 个处理功能在 Python 后端用 OpenCV 处理，存新图到图片库；识图将预览图片作为模板发送到设备，设备用 `images.matchTemplate` 匹配，返回坐标。前端执行按钮按 `activeFn` 路由到不同处理函数。

**技术栈：** Python 3.10+, OpenCV (opencv-python), AutoJS6 images API, Vue 3, Element Plus

---

### 任务 1: 添加 OpenCV 依赖

**文件：**
- 修改：`pyproject.toml`

- [ ] **步骤 1：添加 opencv-python 到依赖**

在 `pyproject.toml` 的 `[project] dependencies` 中增加 `"opencv-python"`：

```toml
dependencies = [
    "pywebview>=5,<6",
    "opencv-python",
]
```

- [ ] **步骤 2：安装依赖验证**

```bash
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper
uv add opencv-python
uv run python -c "import cv2; print(cv2.__version__)"
```

预期输出：OpenCV 版本号（如 "4.x.x"）

- [ ] **步骤 3：Commit**

```bash
git add pyproject.toml
git commit -m "feat: 添加 opencv-python 依赖"
```

---

### 任务 2: ImageProcessAPI — 后端图像处理

**文件：**
- 创建：`app/image_process.py`
- 测试：`tests/test_image_process.py`

**ImageProcessAPI 类设计：**

```python
import os
import cv2
import numpy as np
from pathlib import Path
from app.image_api import ImageAPI


class ImageProcessAPI:
    """图像处理 API，4 个功能通过 OpenCV 处理已有图片并另存为新图"""

    def __init__(self, image_api: ImageAPI):
        self._image_api = image_api
        self._image_dir = image_api._image_dir

    def _get_image_path(self, img_id: str) -> str:
        """获取图片完整路径（复用 ImageAPI 的路径校验逻辑）"""
        if ".." in img_id or "/" in img_id or "\\" in img_id:
            raise ValueError("非法文件名")
        fpath = os.path.join(self._image_dir, img_id)
        if not os.path.isfile(fpath):
            raise FileNotFoundError(f"图片不存在: {img_id}")
        return fpath

    def _save_result(self, filename: str, img_array: np.ndarray) -> dict:
        """保存处理后的图片，返回 {success, filename, id}"""
        dst = self._image_api._unique_path(filename)
        cv2.imwrite(dst, img_array)
        return {"success": True, "filename": os.path.basename(dst), "id": os.path.basename(dst)}
```

- [ ] **步骤 1：编写 ImageProcessAPI 测试**

```python
"""ImageProcessAPI 图像处理测试"""

import os
import tempfile

import cv2
import numpy as np
import pytest

from app.image_api import ImageAPI
from app.image_process import ImageProcessAPI


@pytest.fixture
def image_dir():
    with tempfile.TemporaryDirectory() as d:
        yield d


@pytest.fixture
def image_api(image_dir):
    return ImageAPI(image_dir=image_dir)


@pytest.fixture
def proc(image_api):
    return ImageProcessAPI(image_api)


@pytest.fixture
def sample_img(image_api):
    """创建一张 100x80 的测试图片（彩色渐变）"""
    img = np.zeros((80, 100, 3), dtype=np.uint8)
    for x in range(100):
        cv2.line(img, (x, 0), (x, 79), (x * 2 % 256, 128, 255 - x * 2 % 256), 1)
    path = os.path.join(image_api._image_dir, "test_sample.png")
    cv2.imwrite(path, img)
    return "test_sample.png"


class TestCrop:
    def test_crop_success(self, proc, sample_img):
        result = proc.crop_image(sample_img, 10, 20, 50, 30)
        assert result["success"]
        # 验证文件名格式: {x1}_{y1}_{x2}_{y2}.png
        assert result["filename"] == "10_20_60_50.png"

    def test_crop_and_read_back(self, proc, image_api, sample_img):
        result = proc.crop_image(sample_img, 10, 20, 50, 30)
        img_id = result["id"]
        data = image_api.get_image_data(img_id)
        assert data["success"]
        assert data["dataUrl"].startswith("data:image/png;base64,")

    def test_crop_out_of_bounds(self, proc, sample_img):
        result = proc.crop_image(sample_img, 0, 0, 200, 200)
        assert not result["success"]
        assert "超出" in result["reason"]

    def test_crop_invalid_params(self, proc, sample_img):
        result = proc.crop_image(sample_img, 0, 0, 0, 0)
        assert not result["success"]

    def test_crop_nonexistent(self, proc):
        result = proc.crop_image("nonexistent.png", 0, 0, 10, 10)
        assert not result["success"]


class TestGrayscale:
    def test_grayscale_success(self, proc, sample_img):
        result = proc.grayscale_image(sample_img)
        assert result["success"]
        assert "_gray" in result["filename"]

    def test_grayscale_is_actually_gray(self, proc, sample_img, image_dir):
        result = proc.grayscale_image(sample_img)
        img = cv2.imread(os.path.join(image_dir, result["filename"]))
        assert len(img.shape) == 2 or img.shape[2] == 1


class TestThreshold:
    @pytest.mark.parametrize("thresh_type", [
        "binary", "binary_inv", "trunc", "tozero", "tozero_inv", "otsu", "triangle"
    ])
    def test_threshold_types(self, proc, sample_img, thresh_type):
        result = proc.threshold_image(sample_img, thresh_type, 128, 255)
        assert result["success"]
        assert "_threshold" in result["filename"]


class TestAdaptiveThreshold:
    @pytest.mark.parametrize("method", ["mean_c", "gaussian_c"])
    def test_adaptive_methods(self, proc, sample_img, method):
        result = proc.adaptive_threshold(sample_img, method, "binary", 255, 11, 2)
        assert result["success"]
        assert "_binary" in result["filename"]

    def test_adaptive_invalid_block_size(self, proc, sample_img):
        result = proc.adaptive_threshold(sample_img, "mean_c", "binary", 255, 2, 2)
        assert not result["success"]
```

- [ ] **步骤 2：运行测试验证失败**

```bash
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper
uv run pytest tests/test_image_process.py -v
```

预期：ModuleNotFoundError（image_process.py 不存在）

- [ ] **步骤 3：编写 ImageProcessAPI 实现**

```python
"""暴露给前端 JS 的图像处理 API（OpenCV）"""

import os

import cv2
import numpy as np

from app.image_api import ImageAPI


class ImageProcessAPI:
    """图像处理 API，通过 window.pywebview.api 暴露给前端"""

    # OpenCV 阈值类型映射
    _THRESHOLD_TYPES = {
        "binary": cv2.THRESH_BINARY,
        "binary_inv": cv2.THRESH_BINARY_INV,
        "trunc": cv2.THRESH_TRUNC,
        "tozero": cv2.THRESH_TOZERO,
        "tozero_inv": cv2.THRESH_TOZERO_INV,
        "otsu": cv2.THRESH_BINARY | cv2.THRESH_OTSU,
        "triangle": cv2.THRESH_BINARY | cv2.THRESH_TRIANGLE,
    }

    _ADAPTIVE_METHODS = {
        "mean_c": cv2.ADAPTIVE_THRESH_MEAN_C,
        "gaussian_c": cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
    }

    _BINARY_TYPES = {
        "binary": cv2.THRESH_BINARY,
        "binary_inv": cv2.THRESH_BINARY_INV,
    }

    def __init__(self, image_api: ImageAPI):
        self._image_api = image_api
        self._image_dir = image_api._image_dir

    def _get_image_path(self, img_id: str) -> str:
        if ".." in img_id or "/" in img_id or "\\" in img_id:
            raise ValueError("非法文件名")
        fpath = os.path.join(self._image_dir, img_id)
        if not os.path.isfile(fpath):
            raise FileNotFoundError(f"图片不存在: {img_id}")
        return fpath

    def _save_result(self, filename: str, img_array: np.ndarray) -> dict:
        dst = self._image_api._unique_path(filename)
        cv2.imwrite(dst, img_array)
        return {"success": True, "filename": os.path.basename(dst), "id": os.path.basename(dst)}

    def crop_image(self, img_id: str, x: int, y: int, w: int, h: int) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = cv2.imread(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            h_img, w_img = img.shape[:2]
            if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > w_img or y + h > h_img:
                return {"success": False, "reason": "裁剪区域超出图片边界"}
            cropped = img[y:y + h, x:x + w]
            x2, y2 = x + w, y + h
            return self._save_result(f"{x}_{y}_{x2}_{y2}.png", cropped)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}

    def grayscale_image(self, img_id: str) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = cv2.imread(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            base = os.path.splitext(img_id)[0]
            return self._save_result(f"{base}_gray.png", gray)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}

    def threshold_image(self, img_id: str, type: str, thresh: int, maxval: int) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = cv2.imread(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            if len(img.shape) == 3:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            cv_type = self._THRESHOLD_TYPES.get(type)
            if cv_type is None:
                return {"success": False, "reason": f"不支持的阈值类型: {type}"}
            _, result = cv2.threshold(img, thresh, maxval, cv_type)
            base = os.path.splitext(img_id)[0]
            return self._save_result(f"{base}_threshold.png", result)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}

    def adaptive_threshold(self, img_id: str, method: str, type: str,
                           maxval: int, block: int, c: int) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = cv2.imread(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            if len(img.shape) == 3:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            cv_method = self._ADAPTIVE_METHODS.get(method)
            cv_type = self._BINARY_TYPES.get(type)
            if cv_method is None:
                return {"success": False, "reason": f"不支持的自适应方法: {method}"}
            if cv_type is None:
                return {"success": False, "reason": f"不支持的阈值类型: {type}"}
            if block < 3 or block % 2 == 0:
                return {"success": False, "reason": "块大小必须为 >= 3 的奇数"}
            result = cv2.adaptiveThreshold(img, maxval, cv_method, cv_type, block, c)
            base = os.path.splitext(img_id)[0]
            return self._save_result(f"{base}_binary.png", result)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}
```

- [ ] **步骤 4：运行测试验证通过**

```bash
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper
uv run pytest tests/test_image_process.py -v
```

预期：所有测试 PASS

- [ ] **步骤 5：Commit**

```bash
git add app/image_process.py tests/test_image_process.py
git commit -m "feat: 实现 ImageProcessAPI 裁剪/灰度化/阈值化/二值化"
```

---

### 任务 3: 设备端 — autojs-server.js 新增 /find-image 端点

**文件：**
- 修改：`autojs-server.js`

- [ ] **步骤 1：在 autojs-server.js 添加 handleFindImage 和路由**

在 `handleScreenshot` 之后添加 `handleFindImage`：

```javascript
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
        var screen = captureScreen();
        if (!screen) {
            template.recycle();
            sendJson(outputStream, 500, { success: false, error: "截图失败" });
            return;
        }
        var threshold = params.threshold || 0.7;
        var options = { threshold: threshold };
        if (params.region) {
            options.region = params.region;
        }
        var result = images.matchTemplate(screen, template, options);
        screen.recycle();
        template.recycle();

        var matches = [];
        if (result && result.matches) {
            for (var i = 0; i < result.matches.length; i++) {
                matches.push({
                    x: result.matches[i].point.x,
                    y: result.matches[i].point.y,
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

在 `route()` 函数中添加路由：

```javascript
} else if (path === "/find-image" && method === "POST") {
    handleFindImage(outputStream, body);
}
```

- [ ] **步骤 2：验证语法正确性**

自动 JS 代码无法直接测试，手动审查代码确认 AutoJS API 调用正确：
- `images.fromBase64(str)` 存在
- `captureScreen()` 存在
- `images.matchTemplate(img, template[, options])` 存在
- `Match` 对象有 `.point.x`, `.point.y`, `.similarity`
- `Bitmap.recycle()` 释放内存

- [ ] **步骤 3：Commit**

```bash
git add autojs-server.js
git commit -m "feat: autojs-server 新增 /find-image 端点"
```

---

### 任务 4: 后端 — connection.py + script_api.py 识图支持

**文件：**
- 修改：`app/connection.py`
- 修改：`app/script_api.py`
- 测试：`tests/test_api.py`（追加）
- 测试：`tests/test_script_api.py`（追加）

- [ ] **步骤 1：在 connection.py 添加 find_image() 方法**

```python
def find_image(self, template_base64: str, threshold: float = 0.7,
               region: dict | None = None, timeout: float = 30.0) -> dict:
    """POST /find-image 在设备屏幕上匹配模板图片

    Args:
        template_base64: 模板图片的 base64 编码
        threshold: 匹配阈值 (0~1)
        region: 可选搜索区域 {x, y, w, h}

    Returns:
        dict: {"success": true, "matches": [...], "matchCount": N}

    Raises:
        ConnectionError
    """
    url = f"{self.base_url}/find-image"
    body_dict = {"image": template_base64, "threshold": threshold}
    if region:
        body_dict["region"] = region
    body = json.dumps(body_dict).encode("utf-8")
    try:
        req = urllib.request.Request(url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode("utf-8", errors="replace")).get("error", "")
        except Exception:
            pass
        msg = detail or f"HTTP {e.code}"
        raise ConnectionError(f"find-image 失败: {msg}") from e
    except Exception as e:
        raise ConnectionError(f"find-image 失败: {e}") from e
```

- [ ] **步骤 2：在 script_api.py 添加 find_image_on_device() 方法**

```python
def find_image_on_device(self, device_id: str, img_id: str,
                          threshold: float = 0.7,
                          region: dict | None = None,
                          image_api: ImageAPI | None = None) -> dict:
    """将本地图片作为模板发送到设备进行匹配

    Args:
        device_id: 设备 ID
        img_id: 图片 ID（模板）
        threshold: 匹配阈值
        region: 可选搜索区域
        image_api: ImageAPI 实例（用于读取图片数据）

    Returns:
        dict: {"device_id", "success", "matches", "matchCount", "error"}
    """
    conn = self._connections.get(device_id)
    if not conn:
        raise ValueError(f"设备不在线或不存在: {device_id}")

    # 读取模板图片
    if not image_api:
        return {"device_id": device_id, "success": False, "error": "缺少 image_api", "matches": [], "matchCount": 0}

    img_result = image_api.get_image_data(img_id)
    if not img_result["success"]:
        return {"device_id": device_id, "success": False, "error": img_result.get("reason", "图片读取失败"), "matches": [], "matchCount": 0}

    # 从 dataUrl 中提取 base64
    data_url = img_result["dataUrl"]
    b64 = data_url.split(",", 1)[1] if "," in data_url else data_url

    try:
        resp = conn.find_image(b64, threshold=threshold, region=region)
        matches = resp.get("matches", [])
        return {
            "device_id": device_id,
            "success": True,
            "matches": matches,
            "matchCount": len(matches),
            "error": None,
        }
    except ConnectionError as e:
        return {
            "device_id": device_id,
            "success": False,
            "matches": [],
            "matchCount": 0,
            "error": str(e),
        }
```

注意：需要在 script_api.py 顶部导入 `from app.image_api import ImageAPI`，`find_image_on_device` 的 `image_api` 参数使用类型注解 `from typing import Optional` 或直接使用类型。

- [ ] **步骤 3：添加 find_image 测试**

在 `test_api.py` 中追加：

```python
def test_find_image_success(self, mock_server):
    conn = DeviceConnection("127.0.0.1", mock_server.port, timeout=2.0)
    b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    result = conn.find_image(b64, threshold=0.8)
    assert result["success"]
    assert "matches" in result
```

在 `test_script_api.py` 中追加：

```python
def test_find_image_on_device(self, api, mock_server, image_api):
    import tempfile, os, cv2, numpy as np
    img = np.zeros((10, 10, 3), dtype=np.uint8)
    img_path = os.path.join(image_api._image_dir, "template.png")
    cv2.imwrite(img_path, img)

    api.add_device_connection("dev1", "127.0.0.1", mock_server.port)
    result = api.find_image_on_device("dev1", "template.png", threshold=0.8, image_api=image_api)
    assert result["success"]
```

- [ ] **步骤 4：运行测试验证通过**

```bash
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper
uv run pytest tests/test_api.py tests/test_script_api.py -v
```

- [ ] **步骤 5：Commit**

```bash
git add app/connection.py app/script_api.py tests/test_api.py tests/test_script_api.py
git commit -m "feat: 后端识图支持 — DeviceConnection.find_image + ScriptAPI.find_image_on_device"
```

---

### 任务 5: RootAPI — main.py 新增转发

**文件：**
- 修改：`main.py`

- [ ] **步骤 1：在 main.py 注册 ImageProcessAPI 并新增转发方法**

在 import 区域添加：

```python
from app.image_process import ImageProcessAPI
```

在 `__init__` 中添加：

```python
self._image_proc = ImageProcessAPI(self._image)
```

在 `# ---- ImageAPI 转发 ----` 区域后新增：

```python
# ---- ImageProcessAPI 转发 ----

def crop_image(self, img_id: str, x: int, y: int, w: int, h: int) -> dict:
    return self._image_proc.crop_image(img_id, x, y, w, h)

def grayscale_image(self, img_id: str) -> dict:
    return self._image_proc.grayscale_image(img_id)

def threshold_image(self, img_id: str, type: str, thresh: int, maxval: int) -> dict:
    return self._image_proc.threshold_image(img_id, type, thresh, maxval)

def adaptive_threshold(self, img_id: str, method: str, type: str,
                        maxval: int, block: int, c: int) -> dict:
    return self._image_proc.adaptive_threshold(img_id, method, type, maxval, block, c)

def find_image_on_device(self, device_id: str, img_id: str,
                          threshold: float = 0.7,
                          region: dict | None = None) -> dict:
    return self._script.find_image_on_device(device_id, img_id, threshold=threshold,
                                              region=region, image_api=self._image)
```

- [ ] **步骤 2：验证完整性**

```bash
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper
uv run python -c "
from main import _RootAPI
# 验证 5 个新方法存在
api = _RootAPI()
assert hasattr(api, 'crop_image')
assert hasattr(api, 'grayscale_image')
assert hasattr(api, 'threshold_image')
assert hasattr(api, 'adaptive_threshold')
assert hasattr(api, 'find_image_on_device')
print('OK: 5 个新方法已注册')
"
```

- [ ] **步骤 3：Commit**

```bash
git add main.py
git commit -m "feat: RootAPI 新增 5 个图像处理转发方法"
```

---

### 任务 6: 前端类型声明

**文件：**
- 修改：`frontend/src/pywebview.d.ts`

- [ ] **步骤 1：添加 5 个新 API 类型签名**

在 `screenshot_multi` 之后添加：

```typescript
// 图像处理
crop_image: (img_id: string, x: number, y: number, w: number, h: number) => Promise<{
  success: boolean; filename?: string; id?: string; reason?: string
}>
grayscale_image: (img_id: string) => Promise<{
  success: boolean; filename?: string; id?: string; reason?: string
}>
threshold_image: (img_id: string, type: string, thresh: number, maxval: number) => Promise<{
  success: boolean; filename?: string; id?: string; reason?: string
}>
adaptive_threshold: (img_id: string, method: string, type: string, maxval: number, block: number, c: number) => Promise<{
  success: boolean; filename?: string; id?: string; reason?: string
}>
find_image_on_device: (device_id: string, img_id: string, threshold?: number, region?: { x: number; y: number; w: number; h: number } | null) => Promise<{
  device_id: string; success: boolean; matches?: { x: number; y: number; similarity: number }[]; matchCount?: number; error?: string | null
}>
```

- [ ] **步骤 2：验证类型编译**

```bash
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper/frontend
npx vue-tsc --noEmit
```

- [ ] **步骤 3：Commit**

```bash
git add frontend/src/pywebview.d.ts
git commit -m "feat: 新增图像处理 API 类型声明"
```

---

### 任务 7: 前端 — ImageModule.vue 执行路由改造

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：修改执行按钮绑定**

第 249 行：
```html
<el-button type="primary" size="small" class="exec-btn" @click="executeScreenshot">▶ 执行</el-button>
```
改为：
```html
<el-button type="primary" size="small" class="exec-btn" @click="executeByFunction">▶ 执行</el-button>
```

- [ ] **步骤 2：添加 executeByFunction 路由和 5 个执行函数**

在 `executeScreenshot` 函数之前添加：

```typescript
// ---- 图像处理功能 ----

async function executeByFunction() {
  switch (activeFn.value) {
    case 'screenshot': return executeScreenshot()
    case 'crop': return executeCrop()
    case 'grayscale': return executeGrayscale()
    case 'threshold': return executeThreshold()
    case 'binary': return executeBinary()
    case 'recognize': return executeFindImage()
  }
}

function getCurrentImageId(): string | null {
  return selectedImage.value?.id || null
}

async function executeImageProcess(apiMethod: string, paramsObj: Record<string, any>): Promise<void> {
  const imgId = getCurrentImageId()
  if (!imgId) {
    ElMessage.warning('请先在图片列表中选择一张图片')
    return
  }
  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('此功能需要 pywebview 环境')
    return
  }
  try {
    const result = await (api as any)[apiMethod](imgId, ...Object.values(paramsObj))
    if (result.success) {
      ElMessage.success('处理成功')
      await refreshImageList()
      if (images.length > 0) {
        selectedId.value = images[0].id
      }
    } else {
      ElMessage.error(result.reason || '处理失败')
    }
  } catch (e) {
    ElMessage.error('处理失败: ' + String(e))
  }
}

async function executeCrop() {
  const p = params.crop
  await executeImageProcess('crop_image', [
    p.x, p.y, p.width, p.height
  ])
}

async function executeGrayscale() {
  await executeImageProcess('grayscale_image', [])
}

async function executeThreshold() {
  const p = params.threshold
  await executeImageProcess('threshold_image', [
    p.type, p.threshold_value, p.max_value
  ])
}

async function executeBinary() {
  const p = params.binary
  await executeImageProcess('adaptive_threshold', [
    p.adaptive_method, p.threshold_type, p.max_value, p.block_size, p.c_constant
  ])
}

async function executeFindImage() {
  const imgId = getCurrentImageId()
  if (!imgId) {
    ElMessage.warning('请先在图片列表中选择一张图片作为模板')
    return
  }
  const ids = [...deviceSelectedIds.value]
  if (ids.length === 0) {
    ElMessage.warning('请先在设备面板中勾选设备')
    return
  }

  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('识图功能需要 pywebview 环境')
    return
  }

  const p = params.recognize
  const region = (p.region_x !== undefined && p.region_y !== undefined &&
                  p.region_w !== undefined && p.region_h !== undefined)
    ? { x: p.region_x, y: p.region_y, w: p.region_w, h: p.region_h }
    : null

  try {
    const results = await Promise.all(ids.map(device_id =>
      api.find_image_on_device(device_id, imgId, p.threshold, region)
    ))

    for (const r of results) {
      if (r.success && r.matches && r.matches.length > 0) {
        const matchInfo = r.matches.map((m: any, i: number) =>
          `  ${i + 1}. (${m.x}, ${m.y}) 相似度: ${m.similarity.toFixed(4)}`
        ).join('\n')
        ElMessageBox.alert(
          `设备 ${r.device_id.slice(0, 8)}:\n${matchInfo}`,
          '识图结果',
          { confirmButtonText: '确定', dangerouslyUseHTMLString: false }
        )
      } else {
        ElMessage.info(`设备 ${r.device_id.slice(0, 8)}: 未找到匹配 (${r.error || '无匹配'})`)
      }
    }
  } catch (e) {
    ElMessage.error('识图失败: ' + String(e))
  }
}
```

注意：`executeImageProcess` 使用 `(api as any)[apiMethod]` 因为 pywebview.d.ts 类型还不包含动态方法名。这将通过 `<any>` 类型断言绕过检查。

- [ ] **步骤 3：验证前端编译**

```bash
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper/frontend
npx vue-tsc --noEmit
```

- [ ] **步骤 4：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: ImageModule 执行按钮按功能路由，实现 5 个处理函数"
```

---

### 任务 8: 前端 — 裁剪覆盖层（预览区拖拽选框）

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：添加裁剪覆盖层 canvas 和样式**

在预览区 `<img>` 之后、`.info-bar` 之前添加裁剪覆盖层：

```html
<canvas v-if="activeFn === 'crop' && selectedImage"
  ref="cropCanvasRef"
  class="crop-overlay"
  @mousedown="onCropMouseDown"
  @mousemove="onCropMouseMove"
  @mouseup="onCropMouseUp"
  @mouseleave="onCropMouseLeave"
/>
```

添加 CSS 样式：

```css
.crop-overlay {
  position: absolute; top: 0; left: 0;
  width: 100%; height: 100%;
  cursor: crosshair; z-index: 5;
}
```

- [ ] **步骤 2：添加裁剪状态和逻辑**

在 `<script>` 中添加状态：

```typescript
const cropCanvasRef = ref<HTMLCanvasElement | null>(null)
const isCropping = ref(false)
const cropStart = ref({ x: 0, y: 0 })
```

添加裁剪事件处理函数：

```typescript
// ---- 裁剪覆盖层 ----

function getImageCoords(clientX: number, clientY: number): { x: number; y: number } | null {
  const container = previewContainerRef.value
  if (!container || !selectedImage.value) return null
  const rect = container.getBoundingClientRect()
  const mx = clientX - rect.left
  const my = clientY - rect.top
  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y
  return {
    x: Math.round((mx - tx) / zoomLevel.value),
    y: Math.round((my - ty) / zoomLevel.value),
  }
}

function onCropMouseDown(e: MouseEvent) {
  if (e.button !== 0 || activeFn.value !== 'crop') return
  const coords = getImageCoords(e.clientX, e.clientY)
  if (!coords) return
  isCropping.value = true
  cropStart.value = coords
  params.crop.x = coords.x
  params.crop.y = coords.y
  params.crop.width = 0
  params.crop.height = 0
}

function onCropMouseMove(e: MouseEvent) {
  if (!isCropping.value || activeFn.value !== 'crop') return
  const coords = getImageCoords(e.clientX, e.clientY)
  if (!coords) return
  const x = Math.min(cropStart.value.x, coords.x)
  const y = Math.min(cropStart.value.y, coords.y)
  const w = Math.abs(coords.x - cropStart.value.x)
  const h = Math.abs(coords.y - cropStart.value.y)
  params.crop.x = Math.max(0, x)
  params.crop.y = Math.max(0, y)
  params.crop.width = Math.min(w, (selectedImage.value?.width || 0) - params.crop.x)
  params.crop.height = Math.min(h, (selectedImage.value?.height || 0) - params.crop.y)
  drawCropOverlay()
}

function onCropMouseUp() {
  isCropping.value = false
}

function onCropMouseLeave() {
  isCropping.value = false
}

function drawCropOverlay() {
  const canvas = cropCanvasRef.value
  if (!canvas || !selectedImage.value) return
  const ctx = canvas.getContext('2d')!
  const container = previewContainerRef.value!
  canvas.width = container.clientWidth
  canvas.height = container.clientHeight

  const { x, y, width, height } = params.crop
  const tx = centerOffset.value.x + panOffset.value.x
  const ty = centerOffset.value.y + panOffset.value.y

  // 半透明遮罩
  ctx.fillStyle = 'rgba(0, 0, 0, 0.3)'
  ctx.fillRect(0, 0, canvas.width, canvas.height)

  // 清空选区
  ctx.clearRect(
    tx + x * zoomLevel.value,
    ty + y * zoomLevel.value,
    width * zoomLevel.value,
    height * zoomLevel.value
  )

  // 选区边框
  ctx.strokeStyle = '#409eff'
  ctx.lineWidth = 2
  ctx.strokeRect(
    tx + x * zoomLevel.value,
    ty + y * zoomLevel.value,
    width * zoomLevel.value,
    height * zoomLevel.value
  )
}
```

- [ ] **步骤 3：在参数输入变化时重绘裁剪框**

添加 watch：

```typescript
watch(() => [params.crop.x, params.crop.y, params.crop.width, params.crop.height], () => {
  if (activeFn.value === 'crop') {
    nextTick(() => drawCropOverlay())
  }
})
```

- [ ] **步骤 4：在 activeFn 切换或预览变化时处理裁剪覆盖层**

在 `activeFn` 切换时触发重绘或清理：

```typescript
watch(activeFn, (fn) => {
  if (fn === 'crop') {
    nextTick(() => drawCropOverlay())
  }
})
```

- [ ] **步骤 5：在缩放/平移后重绘裁剪框**

在 `onWheel`、`onMouseUp`（拖拽平移结束后）、`resetView` 中，如果是 crop 模式，调用 `drawCropOverlay()`。

- [ ] **步骤 6：验证前端编译**

```bash
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper/frontend
npx vue-tsc --noEmit
```

- [ ] **步骤 7：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 裁剪模式预览区拖拽选框 + 参数双向同步"
```

---

## 验证

全部完成后，整体验证：

```bash
# 1. Python 测试
cd /c/Users/Administrator/Desktop/kming/project/autojs-helper
uv run pytest -v

# 2. 前端类型检查
cd frontend
npx vue-tsc --noEmit

# 3. 手动功能验证（需要 pywebview 环境）：
#   - 打开应用，选中一张图片
#   - 测试裁剪：拖拽选框 / 输入参数 → 执行 → 新图出现在列表
#   - 测试灰度化：选中图片 → 灰度化 → 执行 → 新图带 _gray 后缀
#   - 测试阈值化：设置参数 → 执行 → 新图带 _threshold 后缀
#   - 测试二值化：设置参数 → 执行 → 新图带 _binary 后缀
#   - 测试识图：选中模板图 → 勾选设备 → 执行 → 弹窗显示匹配坐标
```
