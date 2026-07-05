"""暴露给前端 JS 的图片管理 API"""

import base64
import os
import struct
import shutil
from datetime import datetime
from pathlib import Path
from typing import Optional

import webview


class ImageAPI:
    """图片管理 API，通过 window.pywebview.api 暴露给前端"""

    def __init__(self, image_dir: Optional[str] = None):
        self._image_dir = image_dir or str(Path.home() / ".autojs-helper" / "images")
        os.makedirs(self._image_dir, exist_ok=True)

    @staticmethod
    def _get_image_dimensions(fpath: str) -> tuple[int, int]:
        """用标准库解析图片文件头获取宽高，失败返回 (0, 0)"""
        try:
            with open(fpath, 'rb') as f:
                header = f.read(32)
                if header[:8] == b'\x89PNG\r\n\x1a\n':
                    w, h = struct.unpack('>II', header[16:24])
                    return w, h
                if header[:2] == b'\xff\xd8':
                    f.seek(2)
                    while True:
                        chunk = f.read(4)
                        if len(chunk) < 4:
                            break
                        marker, length = struct.unpack('>HH', chunk)
                        if length < 2:
                            break
                        if marker in (0xffc0, 0xffc1, 0xffc2):
                            data = f.read(length - 2)
                            h, w = struct.unpack('>HH', data[1:5])
                            return w, h
                        f.seek(length - 2, 1)
                if header[:2] == b'BM':
                    w, h = struct.unpack('<II', header[18:26])
                    return w, abs(h)
                if header[:3] == b'GIF':
                    w, h = struct.unpack('<HH', header[6:10])
                    return w, h
        except Exception:
            pass
        return 0, 0

    def _scan_images(self) -> list[dict]:
        """扫描图片目录，返回 ImageItem 列表"""
        results = []
        for fname in os.listdir(self._image_dir):
            if not fname.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")):
                continue
            fpath = os.path.join(self._image_dir, fname)
            try:
                stat = os.stat(fpath)
            except FileNotFoundError:
                continue
            mtime = datetime.fromtimestamp(stat.st_mtime)
            # 时间格式：今天/昨天/日期
            now = datetime.now()
            if mtime.date() == now.date():
                time_str = f"今天 {mtime.strftime('%H:%M')}"
            elif (now.date() - mtime.date()).days == 1:
                time_str = f"昨天 {mtime.strftime('%H:%M')}"
            else:
                time_str = mtime.strftime("%m-%d %H:%M")

            w, h = self._get_image_dimensions(fpath)

            results.append({
                "id": fname,
                "name": fname,
                "time": time_str,
                "width": w,
                "height": h,
                "dataUrl": "",
                "_mtime": stat.st_mtime,  # 排序用
            })
        # 按修改时间倒序
        results.sort(key=lambda x: x["_mtime"], reverse=True)
        for r in results:
            del r["_mtime"]
        return results

    def list_images(self) -> list[dict]:
        """返回图片列表（不含 dataUrl，前端按需加载）"""
        return self._scan_images()

    def get_image_data(self, img_id: str) -> dict:
        """读取图片文件并返回 base64 dataUrl

        返回: {"success": True, "dataUrl": "data:image/png;base64,..."}
              或 {"success": False, "reason": "..."}
        """
        if ".." in img_id or "/" in img_id or "\\" in img_id:
            return {"success": False, "reason": "非法文件名"}

        fpath = os.path.join(self._image_dir, img_id)
        if not os.path.isfile(fpath):
            return {"success": False, "reason": "文件不存在"}

        try:
            with open(fpath, 'rb') as f:
                raw = f.read()

            ext = os.path.splitext(img_id)[1].lower()
            mime = {
                '.png': 'image/png',
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.bmp': 'image/bmp',
                '.gif': 'image/gif',
                '.webp': 'image/webp',
            }.get(ext, 'image/png')

            b64 = base64.b64encode(raw).decode('ascii')
            return {"success": True, "dataUrl": f"data:{mime};base64,{b64}"}
        except OSError as e:
            return {"success": False, "reason": str(e)}

    def import_images(self) -> dict:
        """弹出原生文件选择对话框，复制选中的图片到 image_dir

        返回: {"success": True, "imported": ["f1.png", ...], "failed": [...], "cancelled": False}
              或 {"success": False, "cancelled": True}（用户取消）
        """
        try:
            file_paths = webview.windows[0].create_file_dialog(
                webview.FileDialog.OPEN,
                allow_multiple=True,
                file_types=('图片文件 (*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp)',),
            )
        except Exception:
            # fallback: tkinter
            try:
                import tkinter.filedialog
                from tkinter import Tk
                root = Tk()
                root.withdraw()
                file_paths = tkinter.filedialog.askopenfilenames(
                    title="选择要导入的图片",
                    filetypes=[("图片文件", "*.png *.jpg *.jpeg *.bmp *.gif *.webp")],
                )
                root.destroy()
                file_paths = list(file_paths) if file_paths else None
            except Exception:
                return {"success": False, "cancelled": True, "reason": "无法打开文件对话框"}

        if not file_paths:
            return {"success": False, "cancelled": True}

        imported = []
        failed = []
        for fpath in file_paths:
            if not os.path.isfile(fpath):
                failed.append({"file": os.path.basename(fpath), "reason": "文件不存在"})
                continue
            ext = os.path.splitext(fpath)[1].lower()
            if ext not in (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"):
                failed.append({"file": os.path.basename(fpath), "reason": "不支持的图片格式"})
                continue

            dst = self._unique_path(os.path.basename(fpath))
            try:
                shutil.copy2(fpath, dst)
                imported.append(os.path.basename(dst))
            except OSError as e:
                failed.append({"file": os.path.basename(fpath), "reason": str(e)})

        return {
            "success": len(failed) == 0,
            "imported": imported,
            "failed": failed,
            "cancelled": False,
        }

    def save_image(self, filename: str, data_base64: str) -> dict:
        """保存 base64 图片数据到 image_dir

        返回: {"success": True, "id": "filename.png"}
              或 {"success": False, "reason": "..."}
        """
        if ".." in filename or "/" in filename or "\\" in filename:
            return {"success": False, "reason": "非法文件名"}
        try:
            raw = base64.b64decode(data_base64)
        except ValueError:
            return {"success": False, "reason": "base64 解码失败"}

        dst = self._unique_path(filename)
        try:
            with open(dst, 'wb') as f:
                f.write(raw)
        except OSError as e:
            return {"success": False, "reason": str(e)}

        # 校验写入的文件是否为有效图片
        w, h = self._get_image_dimensions(dst)
        if w == 0 or h == 0:
            os.remove(dst)
            return {"success": False, "reason": "无效的图片数据"}

        return {"success": True, "id": os.path.basename(dst)}

    def _unique_path(self, filename: str) -> str:
        """生成不冲突的文件路径，同名时自动加数字后缀"""
        dst = os.path.join(self._image_dir, filename)
        if not os.path.exists(dst):
            return dst
        base, ext = os.path.splitext(filename)
        for i in range(1, 100):
            dst = os.path.join(self._image_dir, f"{base}_{i}{ext}")
            if not os.path.exists(dst):
                return dst
        # 极低概率：100 个同名已存在，用时间戳
        ts = datetime.now().strftime("%Y%m%d_%H%M%S%f")
        return os.path.join(self._image_dir, f"{base}_{ts}{ext}")

    def delete_images(self, ids: list[str]) -> dict:
        """批量删除图片文件

        返回: {"success": True, "deleted": [...], "failed": [...]}
        """
        deleted = []
        failed = []
        for img_id in ids:
            fpath = os.path.join(self._image_dir, img_id)
            # 防止路径穿越
            if ".." in img_id or "/" in img_id or "\\" in img_id:
                failed.append({"id": img_id, "reason": "非法文件名"})
                continue
            try:
                if os.path.isfile(fpath):
                    os.remove(fpath)
                    deleted.append(img_id)
                else:
                    failed.append({"id": img_id, "reason": "文件不存在"})
            except OSError as e:
                failed.append({"id": img_id, "reason": str(e)})
        return {"success": len(failed) == 0, "deleted": deleted, "failed": failed}

    def download_images(self, ids: list[str]) -> dict:
        """弹出目录选择对话框，复制图片到目标目录

        返回: {"success": True, "cancelled": False, "count": N}
              或 {"success": False, "cancelled": True}（用户取消）
        """
        # 过滤合法文件
        valid_files = []
        for img_id in ids:
            if ".." in img_id or "/" in img_id or "\\" in img_id:
                continue
            fpath = os.path.join(self._image_dir, img_id)
            if os.path.isfile(fpath):
                valid_files.append(fpath)

        if not valid_files:
            return {"success": False, "cancelled": False, "reason": "没有可下载的文件"}

        # 弹出目录选择对话框
        try:
            target_dir = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER)
        except Exception:
            import tkinter.filedialog
            from tkinter import Tk
            root = Tk()
            root.withdraw()
            target_dir = tkinter.filedialog.askdirectory(title="选择保存目录")
            root.destroy()

        if not target_dir:
            return {"success": False, "cancelled": True}
        # pywebview create_file_dialog 始终返回 tuple，FOLDER 模式也是
        if isinstance(target_dir, (tuple, list)):
            target_dir = target_dir[0]

        copied = 0
        for fpath in valid_files:
            try:
                shutil.copy2(fpath, target_dir)
                copied += 1
            except OSError:
                pass

        return {"success": copied > 0, "cancelled": False, "count": copied}

    def rename_image(self, old_name: str, new_name: str) -> dict:
        """重命名图片文件

        返回: {"success": True, "old_name": ..., "new_name": ...}
              或 {"success": False, "reason": "..."}
        """
        # 校验文件名合法性
        if not old_name or not new_name:
            return {"success": False, "reason": "文件名不能为空"}
        if ".." in old_name or "/" in old_name or "\\" in old_name:
            return {"success": False, "reason": "非法文件名"}
        if ".." in new_name or "/" in new_name or "\\" in new_name:
            return {"success": False, "reason": "非法文件名"}

        old_path = os.path.join(self._image_dir, old_name)
        new_path = os.path.join(self._image_dir, new_name)

        if not os.path.isfile(old_path):
            return {"success": False, "reason": "文件不存在"}

        # 校验扩展名一致
        old_ext = os.path.splitext(old_name)[1].lower()
        new_ext = os.path.splitext(new_name)[1].lower()
        if old_ext != new_ext:
            return {"success": False, "reason": f"扩展名不匹配：不能将 {old_ext} 改为 {new_ext}"}

        if os.path.exists(new_path):
            return {"success": False, "reason": "目标文件名已存在"}

        try:
            os.rename(old_path, new_path)
            return {"success": True, "old_name": old_name, "new_name": new_name}
        except OSError as e:
            return {"success": False, "reason": str(e)}
