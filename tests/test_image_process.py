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
        # 文件名格式: {x1}_{y1}_{x2}_{y2}.png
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
        assert "_binary" in result["filename"]

    def test_adaptive_invalid_block_size(self, proc, sample_img):
        result = proc.adaptive_threshold(sample_img, "mean_c", "binary", 255, 2, 2)
        assert not result["success"]
