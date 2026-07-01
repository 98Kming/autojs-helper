# 图片列表批量操作 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 为 ImageModule.vue 左栏图片列表添加多选、全选、批量删除和下载功能。

**架构：**
- 前端：全部改动集中在 `ImageModule.vue`，新增 selectedIds/selectAll/batchVisible 状态，列表项加 checkbox，底部批量操作栏
- 后端：新增 `ImageAPI` 类（`app/image_api.py`），在 `main.py` 通过组合方式挂载，保持现有 API 向后兼容
- 通信：pywebview `js_api` 机制，前端通过 `window.pywebview.api.*` 调用

**技术栈：** Vue 3 + TypeScript + Element Plus + Python pywebview

---

### 任务 1：后端 — ImageAPI 类

**文件：**
- 创建：`app/image_api.py`
- 修改：`main.py:28-38`

- [ ] **步骤 1：创建 `app/image_api.py`**

```python
"""暴露给前端 JS 的图片管理 API"""

import os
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

    def _scan_images(self) -> list[dict]:
        """扫描图片目录，返回 ImageItem 列表"""
        results = []
        for fname in os.listdir(self._image_dir):
            if not fname.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp")):
                continue
            fpath = os.path.join(self._image_dir, fname)
            stat = os.stat(fpath)
            mtime = datetime.fromtimestamp(stat.st_mtime)
            # 时间格式：今天/昨天/日期
            now = datetime.now()
            if mtime.date() == now.date():
                time_str = f"今天 {mtime.strftime('%H:%M')}"
            elif (now.date() - mtime.date()).days == 1:
                time_str = f"昨天 {mtime.strftime('%H:%M')}"
            else:
                time_str = mtime.strftime("%m-%d %H:%M")

            results.append({
                "id": fname,
                "name": fname,
                "time": time_str,
                "width": 0,
                "height": 0,
                "dataUrl": "",
            })
        # 按修改时间倒序
        results.sort(key=lambda x: os.path.getmtime(os.path.join(self._image_dir, x["id"])), reverse=True)
        return results

    def list_images(self) -> list[dict]:
        """返回图片列表（不含 dataUrl，前端按需加载）"""
        return self._scan_images()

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
            target_dir = webview.windows[0].create_file_dialog(webview.FOLDER_DIALOG)
        except Exception:
            import tkinter.filedialog
            from tkinter import Tk
            root = Tk()
            root.withdraw()
            target_dir = tkinter.filedialog.askdirectory(title="选择保存目录")
            root.destroy()

        if not target_dir:
            return {"success": False, "cancelled": True}

        copied = 0
        for fpath in valid_files:
            try:
                shutil.copy2(fpath, target_dir)
                copied += 1
            except OSError:
                pass

        return {"success": True, "cancelled": False, "count": copied}
```

- [ ] **步骤 2：修改 `main.py`，组合 ImageAPI**

在 `main.py` 中，将 `DeviceAPI` 和 `ImageAPI` 组合为一个根 API 对象，保持向后兼容：

修改 `main.py` 的导入部分和 `main()` 函数：

```python
"""autojs-helper 桌面应用入口"""

import os
import sys
from pathlib import Path
import webview
from app.api import DeviceAPI
from app.image_api import ImageAPI   # 新增导入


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
# ... 其余不变 ...
```

同时修改 `main()` 函数：

```python
def main():
    db_path = None
    try:
        db_dir = Path.home() / ".autojs-helper"
        db_dir.mkdir(parents=True, exist_ok=True)
        db_path = str(db_dir / "devices.db")
    except Exception as e:
        print(f"[main] 无法创建数据库目录，以降级内存模式运行: {e}", file=sys.stderr)

    api = _RootAPI(db_path=db_path)    # 改为 _RootAPI
    url = get_frontend_url()
    window = webview.create_window(
        title="AI-AutoJS",
        url=url,
        js_api=api,                     # 传入组合对象
        width=1280,
        height=800,
        min_size=(900, 600),
    )
    webview.start(debug="--debug" in sys.argv)
    api.close()
```

- [ ] **步骤 3：验证后端导入无错误**

运行：`python -c "from app.image_api import ImageAPI; print('OK')"`
预期：输出 "OK"

- [ ] **步骤 4：Commit**

```bash
git add app/image_api.py main.py
git commit -m "feat: 添加 ImageAPI 后端，支持图片列表/删除/下载"
```

---

### 任务 2：前端 — pywebview 类型声明

**文件：**
- 修改：`frontend/src/pywebview.d.ts`

- [ ] **步骤 1：在 `pywebview.d.ts` 中添加图片 API 类型**

```typescript
/** pywebview JS API 类型声明 */

export {}

declare global {
  interface Window {
    pywebview?: {
      api: {
        add_device: (name: string, ip: string, port: number) => Promise<Record<string, unknown>>
        remove_device: (device_id: string) => Promise<void>
        list_devices: () => Promise<Record<string, unknown>[]>
        get_device: (device_id: string) => Promise<Record<string, unknown> | null>
        connect_device: (device_id: string) => Promise<Record<string, unknown>>
        disconnect_device: (device_id: string) => Promise<Record<string, unknown>>

        // 图片管理
        list_images: () => Promise<{
          id: string; name: string; time: string; width: number; height: number; dataUrl: string
        }[]>
        delete_images: (ids: string[]) => Promise<{
          success: boolean; deleted: string[]; failed: { id: string; reason: string }[]
        }>
        download_images: (ids: string[]) => Promise<{
          success: boolean; cancelled: boolean; count?: number; reason?: string
        }>
      }
    }
  }
}
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/pywebview.d.ts
git commit -m "feat: 添加图片 API 类型声明"
```

---

### 任务 3：前端 — ImageModule.vue 多选 + 批量操作功能

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

**改动概览：**
1. 新增 `selectedIds`（reactive Set）、`selectAll`（computed）、`batchVisible`（computed）状态
2. 列表项加 checkbox，点击 `@click.stop` 不干扰预览选中
3. Header 加全选 checkbox
4. 列表底部加批量操作栏（选中时滑入）
5. `batchDelete` / `batchDownload` 方法

- [ ] **步骤 1：检查当前文件状态**

运行：确保没有未提交的改动影响 ImageModule.vue
确认当前文件内容与前面读取的一致。

- [ ] **步骤 2：添加新导入和响应式状态**

在 `<script setup>` 中，在现有 `import` 行后添加 `ElMessage` 和 `ElMessageBox`：

```typescript
import { ref, reactive, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'   // 新增
```

在 `const panelCollapsed = ref(false)` 之后，添加批量操作状态：

```typescript
// ---- 批量操作状态 ----
const selectedIds = reactive(new Set<string>())
const selectAll = computed({
  get: () => images.length > 0 && selectedIds.size === images.length,
  set: (val: boolean) => {
    selectedIds.clear()
    if (val) images.forEach(img => selectedIds.add(img.id))
  },
})
const batchVisible = computed(() => selectedIds.size > 0)
```

- [ ] **步骤 3：修改模板——Header 添加全选 checkbox**

修改 `panel-header` 中"图片列表"行的模板：

```html
<div class="panel-header">
  <span>图片列表</span>
  <span class="header-right">
    <span class="count">{{ images.length }} 张</span>
    <label class="select-all-label" v-if="images.length > 0">
      <el-checkbox v-model="selectAll" size="small" /> 全选
    </label>
  </span>
</div>
```

- [ ] **步骤 4：修改模板——列表项添加 checkbox**

修改 `v-for` 循环中的 `.list-item`，添加 checkbox：

```html
<div v-for="img in images" :key="img.id"
  :class="['list-item', { active: selectedId === img.id }]"
  @click="selectedId = img.id">
  <div class="item-row">
    <el-checkbox size="small"
      :checked="selectedIds.has(img.id)"
      @click.stop="toggleSelect(img.id)" />
    <div class="item-info">
      <div class="item-name">📷 {{ img.name }}</div>
      <div class="item-meta">{{ img.width }}×{{ img.height }} · {{ img.time }}</div>
    </div>
  </div>
</div>
```

- [ ] **步骤 5：添加批量操作栏模板**

在 `.list-items` 之后（`</div>` 闭合后）、`.image-list` 结束前，添加批量操作栏：

```html
<!-- 批量操作栏 -->
<transition name="batch-slide">
  <div v-if="batchVisible" class="batch-bar">
    <div class="batch-label">已选 {{ selectedIds.size }} 张</div>
    <div class="batch-buttons">
      <el-button size="small" @click="batchDownload">下载</el-button>
      <el-button size="small" type="danger" @click="batchDelete">删除</el-button>
    </div>
  </div>
</transition>
```

- [ ] **步骤 6：添加 toggleSelect 方法和批量操作方法**

在现有 `onBeforeUnmount` 之前，添加新方法：

```typescript
// ---- 批量操作 ----
function toggleSelect(id: string) {
  if (selectedIds.has(id)) {
    selectedIds.delete(id)
  } else {
    selectedIds.add(id)
  }
  // 触发响应式更新（reactive Set 的变动需要重新赋值触发）
  const _ = [...selectedIds]  // 仅用于触发响应式追踪
}

async function batchDelete() {
  const ids = [...selectedIds]
  if (ids.length === 0) return

  try {
    await ElMessageBox.confirm(
      `确定删除选中的 ${ids.length} 张图片？此操作不可恢复。`,
      '确认删除',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return // 用户取消
  }

  // 调用后端 API
  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.delete_images(ids)
      if (result.failed.length > 0) {
        ElMessage.warning(`删除 ${result.deleted.length} 张成功，${result.failed.length} 张失败`)
      } else {
        ElMessage.success(`已删除 ${result.deleted.length} 张图片`)
      }
      // 从 images 中移除已删除的
      const deletedSet = new Set(result.deleted)
      for (let i = images.length - 1; i >= 0; i--) {
        if (deletedSet.has(images[i].id)) {
          images.splice(i, 1)
        }
      }
    } catch (e) {
      ElMessage.error('删除失败: ' + String(e))
    }
  } else {
    // 浏览器开发模式 — 直接操作本地数据
    const deleteSet = new Set(ids)
    for (let i = images.length - 1; i >= 0; i--) {
      if (deleteSet.has(images[i].id)) {
        images.splice(i, 1)
      }
    }
    ElMessage.success(`已删除 ${ids.length} 张图片（本地模式）`)
  }

  // 如果当前预览的图片被删除，置空
  selectedIds.clear()
  if (selectedImage.value && deleteSet?.has(selectedImage.value.id)) {
    selectedImage.value = null
  }
}

async function batchDownload() {
  const ids = [...selectedIds]
  if (ids.length === 0) return

  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.download_images(ids)
      if (result.cancelled) {
        // 用户取消，不提示
        return
      }
      if (result.success) {
        ElMessage.success(`已下载 ${result.count} 张图片`)
      } else {
        ElMessage.error(result.reason || '下载失败')
      }
    } catch (e) {
      ElMessage.error('下载失败: ' + String(e))
    }
  } else {
    // 浏览器开发模式 mock
    ElMessage.info('下载功能需要 pywebview 环境')
  }
}
```

- [ ] **步骤 7：添加批量操作栏样式**

在 `<style scoped>` 末尾添加：

```css
/* 批量操作 */
.header-right { display: flex; align-items: center; gap: 8px; }

.select-all-label {
  font-size: 11px; font-weight: 400; cursor: pointer;
  display: flex; align-items: center; gap: 2px;
}

.item-row {
  display: flex; align-items: center; gap: 6px;
}

.item-info { flex: 1; min-width: 0; }

.item-row .item-name { font-size: 12px; font-weight: 500; color: var(--el-text-color-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.item-row .item-meta { font-size: 10px; color: var(--el-text-color-disabled); margin-top: 2px; }

.batch-bar {
  border-top: 1px solid var(--el-border-color-light);
  padding: 8px 10px;
  display: flex; flex-direction: column; gap: 4px;
  background: var(--el-bg-color);
}
.batch-label {
  color: var(--el-color-primary); font-size: var(--el-font-size-extra-small); font-weight: 600;
}
.batch-buttons { display: flex; flex-wrap: wrap; gap: 4px; }

.batch-slide-enter-active, .batch-slide-leave-active {
  transition: all 0.2s ease;
}
.batch-slide-enter-from, .batch-slide-leave-to {
  opacity: 0; transform: translateY(100%);
}
```

同时需要注释或移除旧的 `.item-name` 和 `.item-meta` 样式（它们现在位于 `.item-row > .item-info` 下），以避免冲突：

删除旧的：
```css
.item-name { font-size: 12px; font-weight: 500; color: var(--el-text-color-primary); }
.item-meta { font-size: 10px; color: var(--el-text-color-disabled); margin-top: 2px; }
```

替换为新的（已经在上面步骤中包含）。

- [ ] **步骤 8：验证 TypeScript 编译**

运行：
```bash
cd frontend && npx vue-tsc --noEmit
```

预期：无类型错误

- [ ] **步骤 9：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 图片列表多选/全选/批量删除/下载"
```

---

### 自检清单

1. **规格覆盖度**：
   - [x] 多选 checkbox（规格 1.1）
   - [x] 全选 checkbox（规格 1.2）
   - [x] 批量操作栏 + 下载/删除按钮（规格 1.3）
   - [x] 删除确认弹窗（规格 2.1）
   - [x] 删除后刷新列表/清空预览（规格 2.2-2.4）
   - [x] 下载流程：选择目录 → 复制文件（规格 3）
   - [x] 异常处理：部分删除失败弹 warning、用户取消静默

2. **占位符扫描**：无占位符、TODO、待定内容

3. **类型一致性**：
   - `ImageAPI.list_images()` 返回类型与前端 `ImageItem` 一致
   - `delete_images` / `download_images` 参数和返回值类型前后端一致
