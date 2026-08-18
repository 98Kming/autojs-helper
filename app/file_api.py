"""PC→设备任意文件传输 API"""

import json
import os
from pathlib import Path

import webview

from app.script_api import ScriptAPI


class FileTransferAPI:
    """选择 PC 本地任意文件上传到设备，通过 ScriptAPI 获取设备连接"""

    def __init__(self, script_api: ScriptAPI, state_path: str | None = None):
        self._script = script_api
        self._state_path = state_path or str(Path.home() / ".autojs-helper" / "file_transfer.json")
        self._last_dir = self._load_last_dir()

    def _load_last_dir(self) -> str:
        """读取上次文件选择目录，目录已不存在则视为空"""
        try:
            with open(self._state_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return ""
            d = data.get("last_pick_dir", "")
            return d if d and os.path.isdir(d) else ""
        except (OSError, ValueError):
            return ""

    def _save_last_dir(self, d: str) -> None:
        """持久化上次文件选择目录，失败静默"""
        try:
            os.makedirs(os.path.dirname(self._state_path), exist_ok=True)
            with open(self._state_path, "w", encoding="utf-8") as f:
                json.dump({"last_pick_dir": d}, f)
        except OSError:
            pass

    def _pick_files(self):
        """弹出系统文件对话框多选文件，取消返回 None"""
        try:
            return webview.windows[0].create_file_dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
                directory=self._last_dir,
            )
        except Exception:
            # fallback: tkinter
            try:
                import tkinter.filedialog
                from tkinter import Tk
                root = Tk()
                root.withdraw()
                try:
                    file_paths = tkinter.filedialog.askopenfilenames(
                        title="选择要传输的文件", initialdir=self._last_dir or None,
                    )
                finally:
                    root.destroy()
                return list(file_paths) if file_paths else None
            except Exception:
                # tkinter 也失败（如无显示环境的 TclError），与用户取消等价
                return None

    def upload_files(self, device_id: str, target_dir: str) -> dict:
        """选择本地文件并逐个上传到设备

        Returns:
            dict: {"success", "cancelled", "reason",
                   "results": [{"name", "size", "path", "error"}]}
        """
        conn = self._script.get_connection(device_id)
        if not conn:
            raise ValueError(f"设备不在线或不存在: {device_id}")
        if not target_dir or not target_dir.strip():
            return {"success": False, "cancelled": False, "reason": "目标目录不能为空", "results": []}

        file_paths = self._pick_files()
        if not file_paths:
            return {"success": False, "cancelled": True, "reason": None, "results": []}

        self._last_dir = os.path.dirname(str(file_paths[0]))
        self._save_last_dir(self._last_dir)

        results = []
        for fpath in file_paths:
            entry = {"name": os.path.basename(fpath), "size": 0, "path": None, "error": None}
            if not os.path.isfile(fpath):
                entry["error"] = "文件不存在"
                results.append(entry)
                continue
            try:
                entry["size"] = os.path.getsize(fpath)
                with open(fpath, "rb") as f:
                    data = f.read()
                resp = conn.upload_file(target_dir, entry["name"], data)
                if resp.get("success"):
                    entry["path"] = resp.get("path")
                else:
                    entry["error"] = resp.get("error") or "上传失败"
            except (ConnectionError, OSError) as e:
                entry["error"] = str(e)
            results.append(entry)

        ok_count = sum(1 for r in results if r["error"] is None)
        return {
            "success": ok_count == len(results) and len(results) > 0,
            "cancelled": False,
            "reason": None,
            "results": results,
        }
