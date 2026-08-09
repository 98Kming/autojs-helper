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


class TestSaveResult:
    """_save_result 文件名扩展名规范化"""

    def test_normal_extension(self, proc, sample_img):
        """标准 .png 扩展名不受影响"""
        result = proc.crop_image(sample_img, 0, 0, 10, 10, filename="custom.png")
        assert result["success"]
        assert result["filename"] == "custom.png"

    def test_filename_with_dot_no_extension(self, proc, sample_img):
        """含点号但无标准扩展名（如 登录.战斗）→ 自动追加 .png"""
        result = proc.crop_image(sample_img, 0, 0, 10, 10, filename="登录.战斗")
        assert result["success"]
        assert result["filename"] == "登录.战斗.png"

    def test_filename_with_dot_and_jpg_extension(self, proc, sample_img):
        """含点号且有标准 .jpg 扩展名不受影响"""
        result = proc.crop_image(sample_img, 0, 0, 10, 10, filename="登录.战斗.jpg")
        assert result["success"]
        assert result["filename"] == "登录.战斗.jpg"

    def test_multiple_dots_normal_extension(self, proc, sample_img):
        """多个点号 + 标准扩展名（如 my.file.name.png）不受影响"""
        result = proc.crop_image(sample_img, 0, 0, 10, 10, filename="my.file.name.png")
        assert result["success"]
        assert result["filename"] == "my.file.name.png"

    def test_no_dot_no_extension(self, proc, sample_img):
        """无点号无扩展名 → 自动追加 .png"""
        result = proc.crop_image(sample_img, 0, 0, 10, 10, filename="登录")
        assert result["success"]
        assert result["filename"] == "登录.png"

    def test_same_name_dedup(self, proc, sample_img, image_api):
        """同名含点号文件的去重号应追加在 .png 前"""
        r1 = proc.crop_image(sample_img, 0, 0, 10, 10, filename="登录.战斗")
        assert r1["success"]
        assert r1["filename"] == "登录.战斗.png"
        # 第二次同名 → 应有 _1 后缀
        r2 = proc.crop_image(sample_img, 0, 0, 10, 10, filename="登录.战斗")
        assert r2["success"]
        assert r2["filename"] == "登录.战斗_1.png"


class TestCrop:
    def test_crop_success(self, proc, sample_img):
        result = proc.crop_image(sample_img, 10, 20, 50, 30)
        assert result["success"]
        # 文件名格式: _{x1}_{y1}_{x2}_{y2}.png
        assert result["filename"] == "_10_20_60_50.png"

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
        img = cv2.imread(os.path.join(image_dir, result["filename"]), cv2.IMREAD_UNCHANGED)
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
        assert "_adaptive" in result["filename"]

    def test_adaptive_invalid_block_size(self, proc, sample_img):
        result = proc.adaptive_threshold(sample_img, "mean_c", "binary", 255, 2, 2)
        assert not result["success"]
