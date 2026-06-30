"""autojs-helper 桌面应用入口"""

import os
import sys
from pathlib import Path
import webview
from app.api import DeviceAPI
from app.image_api import ImageAPI


class _RootAPI:
    """组合 DeviceAPI + ImageAPI，保持向后兼容"""
    def __init__(self, db_path=None):
        self._device = DeviceAPI(db_path)
        self._image = ImageAPI()

    def __getattr__(self, name):
        # 优先 device，兜底 image
        for fallback in (self._device, self._image):
            if hasattr(fallback, name):
                return getattr(fallback, name)
        raise AttributeError(name)

    def close(self):
        self._device.close()


def get_frontend_url():
    """根据环境选择 Vite dev server 或构建产物"""
    dev_url = "http://localhost:5173"
    dist_dir = os.path.join(os.path.dirname(__file__), "dist", "index.html")
    if os.path.exists(dist_dir):
        return f"file:///{dist_dir.replace(os.sep, '/')}"
    return dev_url


def main():
    db_path = None
    try:
        db_dir = Path.home() / ".autojs-helper"
        db_dir.mkdir(parents=True, exist_ok=True)
        db_path = str(db_dir / "devices.db")
    except Exception as e:
        print(f"[main] 无法创建数据库目录，以降级内存模式运行: {e}", file=sys.stderr)

    api = _RootAPI(db_path=db_path)
    url = get_frontend_url()
    window = webview.create_window(
        title="AI-AutoJS",
        url=url,
        js_api=api,
        width=1280,
        height=800,
        min_size=(900, 600),
    )
    webview.start(debug="--debug" in sys.argv)
    api.close()


if __name__ == "__main__":
    main()
