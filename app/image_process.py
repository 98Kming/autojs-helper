"""暴露给前端 JS 的图像处理 API（OpenCV）"""

import os

import cv2
import numpy as np

from app.image_api import ImageAPI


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

    def crop_image(self, img_id: str, x: int, y: int, w: int, h: int,
                   filename: str | None = None) -> dict:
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
            name = filename if filename else f"{x}_{y}_{x2}_{y2}.png"
            return self._save_result(name, cropped)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}

    def grayscale_image(self, img_id: str, filename: str | None = None) -> dict:
        try:
            fpath = self._get_image_path(img_id)
            img = cv2.imread(fpath)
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
            img = cv2.imread(fpath)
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
            name = filename if filename else f"{os.path.splitext(img_id)[0]}_binary.png"
            return self._save_result(name, result)
        except (ValueError, FileNotFoundError) as e:
            return {"success": False, "reason": str(e)}
