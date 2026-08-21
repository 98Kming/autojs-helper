"""autojs-helper 桌面应用入口"""

import base64
import os
import sys
import threading
from datetime import datetime
from pathlib import Path
import webview
from app.api import DeviceAPI
from app.file_api import FileTransferAPI
from app.image_api import ImageAPI
from app.image_process import ImageProcessAPI
from app.script_api import ScriptAPI


class _RootAPI:
    """组合 DeviceAPI + ImageAPI

    pywebview 5 用 dir()/inspect 在启动时扫描可用方法，
    因此必须显式定义所有转发方法，不能用 __getattr__ 动态代理。
    """

    def __init__(self, db_path=None, script_dir=None, image_dir=None):
        self._device = DeviceAPI(db_path)
        self._image = ImageAPI(image_dir=image_dir)
        self._script = ScriptAPI(script_dir=script_dir)
        self._image_proc = ImageProcessAPI(self._image)
        self._file = FileTransferAPI(self._script, store=self._device._store)

        # 后台自动重连上次在线的设备，确保 ScriptAPI 也注册连接
        try:
            online_ids = self._device.get_online_ids()
            if online_ids:
                threading.Thread(
                    target=self._auto_reconnect_online,
                    args=(online_ids,),
                    daemon=True,
                ).start()
        except Exception as e:
            print(f"[_RootAPI] 自动重连初始化异常: {e}", file=sys.stderr)

    def _auto_reconnect_online(self, online_ids: list[str]) -> None:
        """后台重连上次在线的设备，通过 connect_device 同时注册 ScriptAPI 连接"""
        for device_id in online_ids:
            try:
                self.connect_device(device_id)
            except ConnectionError:
                pass
            except Exception as e:
                print(f"[_RootAPI] 自动重连异常 {device_id}: {e}", file=sys.stderr)

        # ---- DeviceAPI 转发 ----

    def add_device(self, name: str, ip: str, port: int) -> dict:
        return self._device.add_device(name, ip, port)

    def remove_device(self, device_id: str) -> None:
        return self._device.remove_device(device_id)

    def list_devices(self) -> list[dict]:
        return self._device.list_devices()

    def get_device(self, device_id: str):
        return self._device.get_device(device_id)

    def connect_device(self, device_id: str) -> dict:
        result = self._device.connect_device(device_id)
        dev = self._device.get_device(device_id)
        if dev:
            self._script.add_device_connection(device_id, dev["ip"], dev["port"])
        return result

    def disconnect_device(self, device_id: str) -> dict:
        self._script.remove_device_connection(device_id)
        return self._device.disconnect_device(device_id)

    def close(self):
        self._device.close()

    # ---- 勾选状态 ----

    def set_selected(self, device_id: str, selected: bool) -> dict:
        return self._device.set_selected(device_id, selected)

    def get_remembered_path(self, key: str) -> dict:
        return self._device.get_remembered_path(key)

    def set_remembered_path(self, key: str, path: str) -> dict:
        return self._device.set_remembered_path(key, path)

    # ---- ImageAPI 转发 ----

    def list_images(self) -> list[dict]:
        return self._image.list_images()

    def delete_images(self, ids: list[str]) -> dict:
        return self._image.delete_images(ids)

    def download_images(self, ids: list[str]) -> dict:
        return self._image.download_images(ids)

    def rename_image(self, old_name: str, new_name: str) -> dict:
        return self._image.rename_image(old_name, new_name)

    def import_images(self) -> dict:
        return self._image.import_images()

    def save_image(self, filename: str, data_base64: str) -> dict:
        return self._image.save_image(filename, data_base64)

    def get_image_data(self, img_id: str) -> dict:
        return self._image.get_image_data(img_id)

    # ---- ImageProcessAPI 转发 ----

    def crop_image(self, img_id: str, x: int, y: int, w: int, h: int,
                    filename: str | None = None) -> dict:
        return self._image_proc.crop_image(img_id, x, y, w, h, filename=filename)

    def grayscale_image(self, img_id: str, filename: str | None = None) -> dict:
        return self._image_proc.grayscale_image(img_id, filename=filename)

    def threshold_image(self, img_id: str, type: str, thresh: int, maxval: int,
                        filename: str | None = None) -> dict:
        return self._image_proc.threshold_image(img_id, type, thresh, maxval, filename=filename)

    def adaptive_threshold(self, img_id: str, method: str, type: str,
                            maxval: int, block: int, c: int,
                            filename: str | None = None) -> dict:
        return self._image_proc.adaptive_threshold(img_id, method, type, maxval, block, c, filename=filename)

    def in_range_image(self, img_id: str, lower: str, upper: str,
                       filename: str | None = None) -> dict:
        return self._image_proc.in_range_image(img_id, lower, upper, filename=filename)

    def interval_image(self, img_id: str, color: str, interval: int,
                       filename: str | None = None) -> dict:
        return self._image_proc.interval_image(img_id, color, interval, filename=filename)

    def find_image_on_device(self, device_id: str, img_id: str,
                              threshold: float = 0.7,
                              region: dict | None = None,
                              scale: float = 1.0,
                              scale_target: str = "template") -> dict:
        return self._script.find_image_on_device(device_id, img_id, threshold=threshold,
                                                  region=region, image_api=self._image,
                                                  scale=scale, scale_target=scale_target)

    def ocr_on_device(self, device_id: str, region: dict | None = None,
                      image_base64: str | None = None) -> dict:
        # 只透传 device_id/region/image_base64，timeout 用 ScriptAPI 默认值
        return self._script.ocr_on_device(device_id, region, image_base64)

    def send_image_to_device(self, device_id: str, img_id: str, target_dir: str,
                             overwrite: bool = False) -> dict:
        # 只透传 device_id/img_id/target_dir/overwrite，timeout 用 ScriptAPI 默认值
        return self._script.send_image_to_device(device_id, img_id, target_dir,
                                                 image_api=self._image, overwrite=overwrite)

    def upload_files(self, device_id: str, target_dir: str, overwrite: bool = False) -> dict:
        # 只透传 device_id/target_dir/overwrite，文件选择在 FileTransferAPI 内完成
        return self._file.upload_files(device_id, target_dir, overwrite=overwrite)

    # ---- ScriptAPI 转发 ----

    def script_list(self) -> list[dict]:
        return self._script.script_list()

    def script_read(self, name: str) -> dict:
        try:
            return self._script.script_read(name)
        except FileNotFoundError:
            return {"name": name, "content": None}

    def script_save(self, name: str, content: str, overwrite: bool = False) -> dict:
        return self._script.script_save(name, content, overwrite)

    def script_rename(self, old_name: str, new_name: str) -> dict:
        return self._script.script_rename(old_name, new_name)

    def script_delete(self, name: str) -> dict:
        return self._script.script_delete(name)

    def code_exec(self, device_id: str, code: str) -> dict:
        return self._script.code_exec(device_id, code)

    def code_exec_multi(self, device_ids: list[str], code: str) -> list[dict]:
        return self._script.code_exec_multi(device_ids, code)

    def screenshot_multi(self, device_ids: list[str]) -> list[dict]:
        """多设备截图并保存到图片库"""
        results = self._script.screenshot_multi(device_ids)
        for r in results:
            if r["success"] and r["data"]:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                device_tag = r["device_id"][:8]
                filename = f"{device_tag}_{ts}.jpg"
                b64_data = base64.b64encode(r["data"]).decode("ascii")
                save_result = self._image.save_image(filename, b64_data)
                r["filename"] = save_result.get("id", filename)
            else:
                r["filename"] = None
            r.pop("data", None)  # pywebview 无法序列化 bytes
        return results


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
        text_select=True,
    )
    webview.start(debug="--debug" in sys.argv)
    api.close()


if __name__ == "__main__":
    main()
