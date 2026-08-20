"""暴露给前端 JS 的脚本管理 API"""

import base64
import os
import time
from pathlib import Path
from typing import Optional

from app.connection import DeviceConnection
from app.image_api import ImageAPI


class ScriptAPI:
    """脚本管理 API，通过 window.pywebview.api 暴露给前端"""

    def __init__(self, script_dir: Optional[str] = None):
        self._script_dir = script_dir or str(Path.home() / ".autojs-helper" / "scripts")
        os.makedirs(self._script_dir, exist_ok=True)
        self._connections: dict[str, DeviceConnection] = {}
        self._conn_info: dict[str, dict] = {}

    def _validate_name(self, name: str) -> str:
        """校验脚本名，防止路径穿越"""
        if not name.endswith(".js"):
            name += ".js"
        if ".." in name or "/" in name or "\\" in name:
            raise ValueError("非法文件名")
        return name

    def _unique_path(self, name: str) -> str:
        """生成不冲突的文件路径，同名时自动加 (n) 后缀"""
        name = self._validate_name(name)
        dst = os.path.join(self._script_dir, name)
        if not os.path.exists(dst):
            return dst
        base = name[:-3]  # 去掉 .js
        for i in range(1, 100):
            dst = os.path.join(self._script_dir, f"{base}({i}).js")
            if not os.path.exists(dst):
                return dst
        # 极低概率
        ts = time.strftime("%Y%m%d_%H%M%S")
        return os.path.join(self._script_dir, f"{base}_{ts}.js")

    def script_list(self) -> list[dict]:
        """列出所有 .js 文件，按 mtime 倒序"""
        results = []
        for fname in os.listdir(self._script_dir):
            if not fname.endswith(".js"):
                continue
            fpath = os.path.join(self._script_dir, fname)
            try:
                stat = os.stat(fpath)
            except FileNotFoundError:
                continue
            results.append({
                "name": fname,
                "mtime": stat.st_mtime,
            })
        results.sort(key=lambda x: x["mtime"], reverse=True)
        return results

    def script_read(self, name: str) -> dict:
        """读取脚本文件内容"""
        name = self._validate_name(name)
        fpath = os.path.join(self._script_dir, name)
        if not os.path.isfile(fpath):
            raise FileNotFoundError(f"脚本不存在: {name}")
        with open(fpath, "r", encoding="utf-8") as f:
            content = f.read()
        return {"name": name, "content": content}

    def script_save(self, name: str, content: str, overwrite: bool = False) -> dict:
        """写入/创建脚本文件

        Args:
            name: 文件名
            content: 文件内容
            overwrite: True 时覆盖同名文件，False 时自动加后缀避免冲突
        """
        name = self._validate_name(name)
        if overwrite:
            fpath = os.path.join(self._script_dir, name)
        else:
            fpath = self._unique_path(name)
        with open(fpath, "w", encoding="utf-8") as f:
            f.write(content)
        return {"name": os.path.basename(fpath)}

    def script_rename(self, old_name: str, new_name: str) -> dict:
        """重命名脚本文件"""
        old_name = self._validate_name(old_name)
        new_name = self._validate_name(new_name)
        old_path = os.path.join(self._script_dir, old_name)
        if not os.path.isfile(old_path):
            raise FileNotFoundError(f"脚本不存在: {old_name}")
        new_path = self._unique_path(new_name)
        os.rename(old_path, new_path)
        return {"name": os.path.basename(new_path)}

    def script_delete(self, name: str) -> dict:
        """删除脚本文件"""
        name = self._validate_name(name)
        fpath = os.path.join(self._script_dir, name)
        if os.path.isfile(fpath):
            os.remove(fpath)
        return {}

    # ---- 设备连接管理 ----

    def add_device_connection(self, device_id: str, ip: str, port: int,
                              timeout: float = 5.0) -> None:
        """注册设备连接"""
        conn = DeviceConnection(ip=ip, port=port, timeout=timeout)
        self._connections[device_id] = conn
        self._conn_info[device_id] = {"ip": ip, "port": port}

    def remove_device_connection(self, device_id: str) -> None:
        """移除设备连接"""
        self._connections.pop(device_id, None)
        self._conn_info.pop(device_id, None)

    def get_connection(self, device_id: str) -> Optional[DeviceConnection]:
        """返回设备连接，不存在时返回 None"""
        return self._connections.get(device_id)

    # ---- 代码执行 ----

    def code_exec(self, device_id: str, code: str, timeout: float = 30.0) -> dict:
        """单设备执行代码"""
        conn = self._connections.get(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")
        start = time.monotonic()
        try:
            resp = conn.exec_script(code, timeout=timeout)
            elapsed = int((time.monotonic() - start) * 1000)
            info = self._conn_info.get(device_id, {})
            return {
                "device_id": device_id,
                "ip": info.get("ip", ""),
                "result": resp.get("result", ""),
                "error": resp.get("message") if resp.get("status") == "error" else None,
                "elapsed_ms": elapsed,
            }
        except ConnectionError as e:
            elapsed = int((time.monotonic() - start) * 1000)
            return {
                "device_id": device_id,
                "ip": "",
                "result": None,
                "error": str(e),
                "elapsed_ms": elapsed,
            }

    def code_exec_multi(self, device_ids: list[str], code: str,
                        timeout: float = 30.0) -> list[dict]:
        """多设备并行执行代码"""
        import concurrent.futures
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(device_ids)) as executor:
            fut_map = {
                executor.submit(self.code_exec, did, code, timeout): did
                for did in device_ids
            }
            for future in concurrent.futures.as_completed(fut_map):
                try:
                    results.append(future.result())
                except Exception as e:
                    results.append({
                        "device_id": fut_map[future],
                        "ip": "",
                        "result": None,
                        "error": str(e),
                        "elapsed_ms": 0,
                    })
        return results

    def screenshot(self, device_id: str, timeout: float = 30.0) -> dict:
        """单设备截图

        Args:
            device_id: 设备 ID
            timeout: 超时秒数

        Returns:
            dict: {"device_id": str, "success": bool, "data": bytes | None, "error": str | None}
        """
        conn = self._connections.get(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")
        try:
            raw_bytes = conn.screenshot(timeout=timeout)
            return {
                "device_id": device_id,
                "success": True,
                "data": raw_bytes,
                "error": None,
            }
        except ConnectionError as e:
            return {
                "device_id": device_id,
                "success": False,
                "data": None,
                "error": str(e),
            }

    def screenshot_multi(self, device_ids: list[str], timeout: float = 30.0) -> list[dict]:
        """多设备并行截图

        Args:
            device_ids: 设备 ID 列表
            timeout: 超时秒数

        Returns:
            list[dict]: 每个设备的截图结果
        """
        import concurrent.futures
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(device_ids)) as executor:
            fut_map = {executor.submit(self.screenshot, did, timeout): did for did in device_ids}
            for future in concurrent.futures.as_completed(fut_map):
                try:
                    results.append(future.result())
                except Exception as e:
                    results.append({
                        "device_id": fut_map[future],
                        "success": False,
                        "data": None,
                        "error": str(e),
                    })
        return results

    def find_image_on_device(self, device_id: str, img_id: str,
                              threshold: float = 0.7,
                              region: dict | None = None,
                              image_api: ImageAPI | None = None,
                              scale: float = 1.0,
                              scale_target: str = "template") -> dict:
        """将本地图片作为模板发送到设备进行匹配

        Args:
            device_id: 设备 ID
            img_id: 图片 ID（模板）
            threshold: 匹配阈值
            region: 可选搜索区域
            image_api: ImageAPI 实例（用于读取图片数据）
            scale: 缩放比例 0.01~1.0（1.0 不缩放，只缩不放）
            scale_target: 缩放对象 "template"（模板图）/ "screen"（屏幕截图）

        Returns:
            dict: {"device_id", "success", "matches", "matchCount", "error"}
        """
        conn = self._connections.get(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")

        if not image_api:
            return {
                "device_id": device_id, "success": False,
                "matches": [], "matchCount": 0,
                "error": "缺少 image_api",
            }

        img_result = image_api.get_image_data(img_id)
        if not img_result["success"]:
            return {
                "device_id": device_id, "success": False,
                "matches": [], "matchCount": 0,
                "error": img_result.get("reason", "图片读取失败"),
            }

        # 从 dataUrl 中提取 base64
        data_url = img_result["dataUrl"]
        b64 = data_url.split(",", 1)[1] if "," in data_url else data_url

        try:
            resp = conn.find_image(b64, threshold=threshold, region=region,
                                   scale=scale, scale_target=scale_target)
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

    def send_image_to_device(self, device_id: str, img_id: str, target_dir: str,
                             image_api: ImageAPI | None = None,
                             timeout: float = 60.0,
                             overwrite: bool = False) -> dict:
        """将图片库中的图片上传到设备存储

        Args:
            device_id: 设备 ID
            img_id: 图片 ID（即图片库文件名）
            target_dir: 设备端目标目录（绝对路径）
            image_api: ImageAPI 实例（用于读取图片数据）
            timeout: 超时秒数（大图传输预留）
            overwrite: True 时覆盖同名文件，False 时设备端自动改名

        Returns:
            dict: {"device_id", "success", "path", "error"}
        """
        conn = self._connections.get(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")

        if not image_api:
            return {
                "device_id": device_id, "success": False,
                "path": None, "error": "缺少 image_api",
            }

        img_result = image_api.get_image_data(img_id)
        if not img_result["success"]:
            return {
                "device_id": device_id, "success": False,
                "path": None, "error": img_result.get("reason", "图片读取失败"),
            }

        data_url = img_result["dataUrl"]
        b64 = data_url.split(",", 1)[1] if "," in data_url else data_url
        try:
            raw = base64.b64decode(b64)
        except ValueError:
            return {
                "device_id": device_id, "success": False,
                "path": None, "error": "图片数据解码失败",
            }

        try:
            resp = conn.upload_file(target_dir, img_id, raw, timeout=timeout, overwrite=overwrite)
            return {
                "device_id": device_id,
                "success": resp.get("success", False),
                "path": resp.get("path"),
                "error": None if resp.get("success", False) else resp.get("error"),
            }
        except ConnectionError as e:
            return {
                "device_id": device_id, "success": False,
                "path": None, "error": str(e),
            }

    def ocr_on_device(self, device_id: str, region: dict | None = None,
                      image_base64: str | None = None,
                      timeout: float = 30.0) -> dict:
        """在设备上执行 OCR 文字识别（屏幕截图或指定图片）

        Args:
            device_id: 设备 ID
            region: 可选识别区域 {x, y, w, h}，不传则识别全屏/整图
            image_base64: 可选图片 base64，传则识别该图片，不传则截屏识别
            timeout: 超时秒数

        Returns:
            dict: {"device_id", "success", "texts", "image_base64",
                   "image_width", "image_height", "error"}
        """
        conn = self._connections.get(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")
        try:
            resp = conn.ocr(region=region, image_base64=image_base64, timeout=timeout)
            return {
                "device_id": device_id,
                "success": resp.get("success", False),
                "texts": resp.get("texts", []),
                "image_base64": resp.get("image_base64"),
                "image_width": resp.get("image_width"),
                "image_height": resp.get("image_height"),
                "error": resp.get("error"),
            }
        except ConnectionError as e:
            return {
                "device_id": device_id,
                "success": False,
                "texts": [],
                "image_base64": None,
                "image_width": None,
                "image_height": None,
                "error": str(e),
            }
