# 图片上传功能 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 为 ImageModule.vue 添加三种图片上传入口：原生文件对话框、拖拽、粘贴

**架构：**
- 后端 `ImageAPI` 新增 `import_images()`（原生对话框选文件并复制到目录）和 `save_image()`（base64 解码保存）
- 前端 `ImageModule.vue` 加三个入口 + `onMounted` 改调 `api.list_images()` 获取真实数据
- `main.py` 增加新方法的转发

**技术栈：** Vue 3 + TypeScript + Element Plus + Python pywebview

---

### 任务 1：后端 — ImageAPI 新增 import_images / save_image

**文件：**
- 修改：`app/image_api.py` — 新增两个方法
- 验证：`main.py` 的 `_RootAPI` 有相同签名转发

- [ ] **步骤 1：在 `app/image_api.py` 添加 `import_images()` 方法**

在 `list_images()` 方法之后添加：

```python
def import_images(self) -> dict:
    """弹出原生文件选择对话框，复制选中的图片到 image_dir

    返回: {"success": True, "imported": ["f1.png", ...], "failed": [...], "cancelled": False}
          或 {"success": False, "cancelled": True}（用户取消）
    """
    try:
        file_paths = webview.windows[0].create_file_dialog(
            webview.OPEN_DIALOG,
            allow_multiple=True,
            file_types=('图片文件 (*.png;*.jpg;*.jpeg;*.bmp;*.gif;*.webp)',),
        )
    except Exception:
        # fallback: tkinter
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

    if not file_paths:
        return {"success": False, "cancelled": True}

    imported = []
    failed = []
    for fpath in file_paths:
        if not os.path.isfile(fpath):
            failed.append({"file": fpath, "reason": "文件不存在"})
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
```

- [ ] **步骤 2：添加 `save_image()` 和 `_unique_path()` 辅助方法**

在 `import_images()` 之后添加：

```python
def save_image(self, filename: str, data_base64: str) -> dict:
    """保存 base64 图片数据到 image_dir

    返回: {"success": True, "id": "filename.png"}
          或 {"success": False, "reason": "..."}
    """
    if ".." in filename or "/" in filename or "\\" in filename:
        return {"success": False, "reason": "非法文件名"}
    try:
        import base64
        raw = base64.b64decode(data_base64)
    except Exception:
        return {"success": False, "reason": "base64 解码失败"}

    dst = self._unique_path(filename)
    try:
        with open(dst, 'wb') as f:
            f.write(raw)
        return {"success": True, "id": os.path.basename(dst)}
    except OSError as e:
        return {"success": False, "reason": str(e)}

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
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(self._image_dir, f"{base}_{ts}{ext}")
```

- [ ] **步骤 3：在 `main.py` 添加新方法的转发**

在 `_RootAPI` 的 `---- ImageAPI 转发 ----` 部分添加：

```python
    def import_images(self) -> dict:
        return self._image.import_images()

    def save_image(self, filename: str, data_base64: str) -> dict:
        return self._image.save_image(filename, data_base64)
```

- [ ] **步骤 4：验证后端**

运行：
```bash
.venv/Scripts/python.exe -c "from app.image_api import ImageAPI; print('OK')"
.pvenv/Scripts/python.exe -c "from main import _RootAPI; api = _RootAPI(); print('import_images' in dir(api), 'save_image' in dir(api))"
```

预期：输出 "OK"，第二行输出 "True True"

- [ ] **步骤 5：Commit**

```bash
git add app/image_api.py main.py
git commit -m "feat: 后端新增 import_images / save_image 图片上传 API"
```

---

### 任务 2：前端 — pywebview 类型声明更新

**文件：**
- 修改：`frontend/src/pywebview.d.ts`

- [ ] **步骤 1：添加 `import_images` 和 `save_image` 类型声明**

在 `download_images` 的类型声明之后添加：

```typescript
        import_images: () => Promise<{
          success: boolean; imported?: string[]; failed?: { file: string; reason: string }[]; cancelled?: boolean
        }>
        save_image: (filename: string, dataBase64: string) => Promise<{
          success: boolean; id?: string; reason?: string
        }>
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/pywebview.d.ts
git commit -m "feat: 添加 import_images / save_image 类型声明"
```

---

### 任务 3：前端 — ImageModule.vue 上传功能 + 列表数据实时化

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：`onMounted` 改为调 `api.list_images()`**

修改 `onMounted`，在生成占位图之前尝试从后端拉取真实列表：

```typescript
onMounted(async () => {
  // 尝试从后端拉取图片列表
  const api = window.pywebview?.api
  if (api) {
    try {
      const list = await api.list_images()
      if (list && list.length > 0) {
        images.length = 0
        images.push(...list.map(item => ({
          ...item,
          dataUrl: '',
        })))
      }
    } catch {
      // 加载失败，保留 mock 数据
    }
  }
  // 占位图（后端图片加载 dataUrl）
  images.forEach(img => {
    img.dataUrl = generatePlaceholder(img.name, img.width, img.height)
  })
  // 初始化选中图片
  ...
})
```

- [ ] **步骤 2：添加 uploadImages 方法**

在 `batchDownload` 之后添加：

```typescript
async function uploadImages() {
  const api = window.pywebview?.api
  if (!api) {
    ElMessage.info('上传功能需要 pywebview 环境')
    return
  }
  try {
    const result = await api.import_images()
    if (result.cancelled) return
    if (result.imported && result.imported.length > 0) {
      ElMessage.success(`已导入 ${result.imported.length} 张图片`)
    }
    if (result.failed && result.failed.length > 0) {
      ElMessage.warning(`${result.failed.length} 张导入失败`)
    }
    await refreshImageList()
  } catch (e) {
    ElMessage.error('上传失败: ' + String(e))
  }
}

async function saveBase64Image(filename: string, dataBase64: string) {
  const api = window.pywebview?.api
  if (!api) return false
  try {
    const result = await api.save_image(filename, dataBase64)
    return result.success
  } catch {
    return false
  }
}

async function refreshImageList() {
  const api = window.pywebview?.api
  if (!api) return
  try {
    const list = await api.list_images()
    if (list) {
      images.length = 0
      images.push(...list.map(item => ({ ...item, dataUrl: '' })))
      // 生成初始占位图
      images.forEach(img => {
        if (!img.dataUrl) {
          img.dataUrl = generatePlaceholder(img.name, img.width, img.height)
        }
      })
      // 清空选中
      selectedIds.clear()
    }
  } catch {
    // 刷新失败不覆盖当前列表
  }
}
```

- [ ] **步骤 3：模板 — header 添加上传按钮**

修改 `panel-header` 模板，在 `</span>` 闭合标签之前添加上传按钮：

```html
<div class="panel-header">
  <span>图片列表</span>
  <span class="header-right">
    <el-button size="small" @click="uploadImages">上传</el-button>
    <span class="count">{{ images.length }} 张</span>
    <label class="select-all-label" v-if="images.length > 0">
      <el-checkbox v-model="selectAll" size="small" /> 全选
    </label>
  </span>
</div>
```

- [ ] **步骤 4：模板 — 拖拽放置区域**

将 `.list-items` 替换为带拖拽事件的包裹：

```html
<div class="list-items-wrapper"
  @dragover.prevent="onDragOver"
  @dragleave.prevent="onDragLeave"
  @drop.prevent="onDrop">
  <div v-if="isDragOver" class="drag-overlay">
    <div class="drag-hint">释放以上传图片</div>
  </div>
  <div class="list-items">
    <div v-for="img in images" :key="img.id"
      ...
    </div>
  </div>
</div>
```

- [ ] **步骤 5：添加拖拽 + 粘贴的 JS 逻辑**

在 `onMounted` 之前添加：

```typescript
// ---- 上传功能 ----
const isDragOver = ref(false)

function onDragOver(e: DragEvent) {
  if (e.dataTransfer?.types.includes('Files')) {
    isDragOver.value = true
  }
}
function onDragLeave() {
  isDragOver.value = false
}
async function onDrop(e: DragEvent) {
  isDragOver.value = false
  const files = e.dataTransfer?.files
  if (!files || files.length === 0) return
  const imageFiles = Array.from(files).filter(f =>
    /\.(png|jpg|jpeg|bmp|gif|webp)$/i.test(f.name)
  )
  if (imageFiles.length === 0) return

  let successCount = 0
  for (const file of imageFiles) {
    const dataBase64 = await fileToBase64(file)
    if (dataBase64 && await saveBase64Image(file.name, dataBase64)) {
      successCount++
    }
  }
  ElMessage.success(`已导入 ${successCount} 张图片`)
  await refreshImageList()
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve) => {
    const reader = new FileReader()
    reader.onload = () => {
      const result = reader.result as string
      // 去掉 data:image/xxx;base64, 前缀
      resolve(result.split(',')[1] || '')
    }
    reader.onerror = () => resolve('')
    reader.readAsDataURL(file)
  })
}

function onPaste(e: ClipboardEvent) {
  const items = e.clipboardData?.items
  if (!items) return
  for (const item of items) {
    if (item.type.startsWith('image/')) {
      const file = item.getAsFile()
      if (!file) continue
      const filename = `clipboard_${new Date().toISOString().replace(/[:.-]/g, '').slice(0, 15)}.png`
      fileToBase64(file).then(async (b64) => {
        if (b64 && await saveBase64Image(filename, b64)) {
          ElMessage.success('已从剪贴板粘贴 1 张图片')
          await refreshImageList()
        }
      })
    }
  }
}
```

- [ ] **步骤 6：注册/移除 paste 事件监听**

在 `onMounted` 中 + `onBeforeUnmount` 中：

```typescript
onMounted(async () => {
  // ... 原有代码 ...
  document.addEventListener('paste', onPaste)
})

onBeforeUnmount(() => {
  document.removeEventListener('paste', onPaste)
  // ... 原有代码 ...
})
```

- [ ] **步骤 7：添加拖拽浮层样式**

在 `<style scoped>` 末尾添加：

```css
/* 上传功能 */
.list-items-wrapper {
  flex: 1; overflow: hidden;
  position: relative;
  display: flex; flex-direction: column;
}
.list-items-wrapper .list-items {
  flex: 1; overflow: auto; padding: 8px;
}
.drag-overlay {
  position: absolute; inset: 0; z-index: 10;
  background: rgba(64, 158, 255, 0.06);
  border: 2px dashed var(--el-color-primary);
  border-radius: 8px; margin: 4px;
  display: flex; align-items: center; justify-content: center;
  pointer-events: none;
}
.drag-hint {
  font-size: 14px; color: var(--el-color-primary); font-weight: 600;
}
```

同时需要调整原有的 `.list-items` 选择器，让它不再包含 `flex: 1`（因为外层 `.list-items-wrapper` 接管了 flex 布局）。将原有 `.list-items { flex: 1; overflow: auto; padding: 8px; }` 替换为 `.list-items { overflow: auto; padding: 8px; }`。

- [ ] **步骤 8：验证 TypeScript 编译**

```bash
cd frontend && ./node_modules/.bin/vue-tsc --noEmit
```

预期：无类型错误

- [ ] **步骤 9：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 图片上传 — 按钮/拖拽/粘贴 + 列表数据实时化"
```

---

### 自检清单

1. **规格覆盖度**：
   - [x] 上传按钮 + 原生对话框（规格 1.1）
   - [x] 拖拽上传（规格 1.2）
   - [x] 剪贴板粘贴（规格 1.3）
   - [x] `import_images()` 后端 API（规格 2.1）
   - [x] `save_image()` 后端 API（规格 2.2）
   - [x] 列表数据实时化（规格 2.3）
   - [x] 同名自动重命名（规格 2.1/2.2）
   - [x] 异常处理：取消/非图片/解码失败/刷新保底

2. **占位符扫描**：无占位符、TODO、待定内容

3. **类型一致性**：
   - `import_images()` 返回类型前后端一致
   - `save_image()` 参数和返回类型前后端一致
