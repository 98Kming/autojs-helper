"""暴露给前端 JS 的图像处理 API（OpenCV）"""

import os

import cv2
import numpy as np

from app.image_api import ImageAPI


def _imread_unicode(path: str) -> np.ndarray | None:
    """用 Python open（支持 Unicode 路径）代替 cv2.imread 读取图片

    cv2.imread 在 Windows 上通过 ANSI API 打开文件，Python 3.13+ UTF-8 模式下
    中文字符会被 CP936 重编码，导致读写不一致。
    """
    try:
        with open(path, 'rb') as f:
            buf = f.read()
        arr = np.frombuffer(buf, dtype=np.uint8)
        return cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except OSError:
        return None


def _imwrite_unicode(path: str, img: np.ndarray) -> bool:
    """用 Python open 代替 cv2.imwrite 写入图片，同上原因"""
    ext = os.path.splitext(path)[1]
    success, buf = cv2.imencode(ext, img)
    if not success:
        return False
    try:
        with open(path, 'wb') as f:
            f.write(buf.tobytes())
        return True
    except OSError:
        return False


class ImageProcessAPI:
    """图像处理 API，通过 window.pywebview.api 暴露给前端"""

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

    _KNOWN_IMG_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tiff", ".tif"}

    def _save_result(self, filename: str, img_array: np.ndarray) -> dict:
        # 确保文件名有合法的图片扩展名（防止 "登录.战斗" 等非标准后缀）
        ext = os.path.splitext(filename)[1]
        if ext.lower() not in self._KNOWN_IMG_EXTS:
            filename += ".png"
        dst = self._image_api._unique_path(filename)
        ok = _imwrite_unicode(dst, img_array)
        return {"success": ok, "filename": os.path.basename(dst), "id": os.path.basename(dst)}

    def crop_image(self, img_id: str, x: int, y: int, w: int, h: int,
                   filename: str | None = None) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = _imread_unicode(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            h_img, w_img = img.shape[:2]
            if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > w_img or y + h > h_img:
                return {"success": False, "reason": "裁剪区域超出图片边界"}
            cropped = img[y:y + h, x:x + w]
            x2, y2 = x + w, y + h
            name = filename if filename else f"_{x}_{y}_{x2}_{y2}.png"
            return self._save_result(name, cropped)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}

    def grayscale_image(self, img_id: str, filename: str | None = None) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = _imread_unicode(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            name = filename if filename else f"{os.path.splitext(img_id)[0]}_gray.png"
            return self._save_result(name, gray)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}

    def threshold_image(self, img_id: str, type: str, thresh: int, maxval: int,
                        filename: str | None = None) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = _imread_unicode(fpath)
            if img is None:
                return {"success": False, "reason": "图片加载失败"}
            if len(img.shape) == 3:
                img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            cv_type = self._THRESHOLD_TYPES.get(type)
            if cv_type is None:
                return {"success": False, "reason": f"不支持的阈值类型: {type}"}
            _, result = cv2.threshold(img, thresh, maxval, cv_type)
            name = filename if filename else f"{os.path.splitext(img_id)[0]}_threshold.png"
            return self._save_result(name, result)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}

    def adaptive_threshold(self, img_id: str, method: str, type: str,
                           maxval: int, block: int, c: int,
                           filename: str | None = None) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = _imread_unicode(fpath)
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
            name = filename if filename else f"{os.path.splitext(img_id)[0]}_adaptive.png"
            return self._save_result(name, result)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}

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
