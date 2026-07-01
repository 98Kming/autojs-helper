"""暴露给前端 JS 的脚本管理 + 代码执行 API"""

import os
import time
from pathlib import Path
from typing import Optional


class ScriptAPI:
    """脚本管理 API，通过 window.pywebview.api 暴露给前端"""

    def __init__(self, script_dir: Optional[str] = None):
        self._script_dir = script_dir or str(Path.home() / ".autojs-helper" / "scripts")
        os.makedirs(self._script_dir, exist_ok=True)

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
        for r in results:
            r["mtime"] = r["mtime"]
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

    def script_save(self, name: str, content: str) -> dict:
        """写入/创建脚本文件，同名时自动加后缀"""
        name = self._validate_name(name)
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
