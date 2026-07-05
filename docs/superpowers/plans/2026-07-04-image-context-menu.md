# 图片列表右键菜单 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 图片列表 el-table 右键菜单，支持下载、重命名、删除单张图片

**架构：** 后端新增 `rename_image` API + 前端自定义右键菜单 div，下载/删除复用现有批量 API

**技术栈：** Python 3.10+ (pywebview / OpenCV), Vue 3 + Element Plus + TypeScript

---

## 文件结构

| 文件 | 职责 | 变更类型 |
|------|------|----------|
| `app/image_api.py` | 新增 `rename_image` 方法 | 修改 |
| `main.py` | 新增 `_RootAPI.rename_image` 转发 | 修改 |
| `frontend/src/pywebview.d.ts` | 新增 `rename_image` 类型声明 | 修改 |
| `frontend/src/components/ImageModule.vue` | 新增右键菜单模板、样式、逻辑 | 修改 |
| `tests/test_root_api.py` | 新增 `rename_image` 转发层测试 | 修改 |

---

### 任务 1：后端 — `ImageAPI.rename_image`

**文件：**
- 修改：`app/image_api.py`（末尾 `download_images` 之后追加）
- 测试：`tests/test_root_api.py`

- [ ] **步骤 1：编写失败的测试**

在 `tests/test_root_api.py` 追加：

```python
class TestRootAPIImageRename:
    """rename_image 转发层 + 功能测试"""

    def test_rename_success(self, root_api, image_dir):
        """正常重命名"""
        # 先创建一张测试图片
        import os
        src = os.path.join(image_dir, "old.png")
        with open(src, "wb") as f:
            f.write(b"dummy")
        result = root_api.rename_image("old.png", "new.png")
        assert result["success"]
        assert result["old_name"] == "old.png"
        assert result["new_name"] == "new.png"
        assert os.path.isfile(os.path.join(image_dir, "new.png"))
        assert not os.path.isfile(src)

    def test_rename_file_not_found(self, root_api):
        """文件不存在返回错误"""
        result = root_api.rename_image("nonexistent.png", "new.png")
        assert not result["success"]
        assert "不存在" in result["reason"]

    def test_rename_extension_mismatch(self, root_api, image_dir):
        """扩展名不匹配返回错误"""
        import os
        src = os.path.join(image_dir, "test.png")
        with open(src, "wb") as f:
            f.write(b"dummy")
        result = root_api.rename_image("test.png", "test.jpg")
        assert not result["success"]
        assert "扩展名" in result["reason"]
        assert os.path.isfile(src)  # 原文件不变

    def test_rename_target_exists(self, root_api, image_dir):
        """目标文件名已存在返回错误"""
        import os
        for name in ["a.png", "b.png"]:
            with open(os.path.join(image_dir, name), "wb") as f:
                f.write(b"dummy")
        result = root_api.rename_image("a.png", "b.png")
        assert not result["success"]
        assert "已存在" in result["reason"]

    def test_rename_illegal_name(self, root_api, image_dir):
        """非法文件名返回错误"""
        import os
        src = os.path.join(image_dir, "safe.png")
        with open(src, "wb") as f:
            f.write(b"dummy")
        result = root_api.rename_image("safe.png", "../evil.png")
        assert not result["success"]
        assert "非法" in result["reason"]
```

- [ ] **步骤 2：运行测试验证失败**

运行：`uv run python -m pytest tests/test_root_api.py -v --tb=short -k "TestRootAPIImageRename"`
预期：5 FAIL，报 `AttributeError: 'ImageAPI' object has no attribute 'rename_image'`

- [ ] **步骤 3：在 `ImageAPI` 中实现 `rename_image`**

追加到 `app/image_api.py`，`download_images` 方法之后：

```python
def rename_image(self, old_name: str, new_name: str) -> dict:
    """重命名图片文件

    返回: {"success": True, "old_name": ..., "new_name": ...}
          或 {"success": False, "reason": "..."}
    """
    # 校验文件名合法性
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
```

- [ ] **步骤 4：在 `_RootAPI` 中添加转发**

在 `main.py` 中 `download_images` 转发后追加：

```python
def rename_image(self, old_name: str, new_name: str) -> dict:
    return self._image.rename_image(old_name, new_name)
```

- [ ] **步骤 5：修复 `test_root_api.py` fixture**

`root_api` fixture 不提供 `image_dir`。需要从 `_RootAPI` 内部拿到 `image_dir`，或直接在 `root_api` fixture 中暴露。修改测试 fixture：

```python
@pytest.fixture
def root_api():
    with tempfile.TemporaryDirectory() as d:
        api = _RootAPI(script_dir=d)
        yield api


@pytest.fixture
def image_dir(root_api):
    """从 _RootAPI 中获取 image_dir"""
    return root_api._image._image_dir
```

或者在每个测试中通过 `root_api._image._image_dir` 获取。使用 fixture 方式更干净。

- [ ] **步骤 6：运行测试验证通过**

运行：`uv run python -m pytest tests/test_root_api.py -v --tb=short -k "TestRootAPIImageRename"`
预期：5 PASS

- [ ] **步骤 7：运行全部测试确认无回归**

运行：`uv run python -m pytest tests/ -v --tb=short`
预期：全部通过

- [ ] **步骤 8：Commit**

```bash
git add app/image_api.py main.py tests/test_root_api.py
git commit -m "feat: 新增 rename_image API（图片重命名）"
```

---

### 任务 2：前端 — 类型声明

**文件：**
- 修改：`frontend/src/pywebview.d.ts`

- [ ] **步骤 1：添加 `rename_image` 类型声明**

在 `pywebview.d.ts` 的图片管理区域（`get_image_data` 之后）追加：

```typescript
rename_image: (old_name: string, new_name: string) => Promise<{
  success: boolean; old_name?: string; new_name?: string; reason?: string
}>
```

- [ ] **步骤 2：Commit**

```bash
git add frontend/src/pywebview.d.ts
git commit -m "feat(pywebview.d.ts): rename_image 类型声明"
```

---

### 任务 3：前端 — 右键菜单 UI（模板 + 样式）

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：在 template 中追加右键菜单**

在 image-module 的 template 末尾（`</div>` 闭合前）或作为根级别的子元素追加：

```vue
<!-- 右键菜单 -->
<teleport to="body">
  <div v-if="contextMenu.visible" class="context-menu"
    :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
    @click.stop @contextmenu.prevent>
    <div class="context-menu-item" @click="ctxDownload">
      <el-icon><Download /></el-icon>
      <span>下载</span>
    </div>
    <div class="context-menu-item" @click="ctxRename">
      <el-icon><Edit /></el-icon>
      <span>重命名</span>
    </div>
    <div class="context-menu-divider" />
    <div class="context-menu-item danger" @click="ctxDelete">
      <el-icon><Delete /></el-icon>
      <span>删除</span>
    </div>
  </div>
</teleport>
<!-- 遮罩层：点击关闭菜单 -->
<div v-if="contextMenu.visible" class="context-menu-mask" @click="closeContextMenu" />
```

同时需要导入 Element Plus 图标：

```typescript
import { Download, Edit, Delete } from '@element-plus/icons-vue'
```

- [ ] **步骤 2：在 style 中追加菜单样式**

在 `<style scoped>` 中追加：

```scss
/* 右键菜单 */
.context-menu-mask {
  position: fixed;
  inset: 0;
  z-index: 999;
  background: transparent;
}
.context-menu {
  position: fixed;
  z-index: 1000;
  min-width: 140px;
  padding: 4px 0;
  background: var(--el-bg-color-overlay);
  border: 1px solid var(--el-border-color-light);
  border-radius: var(--el-border-radius-base);
  box-shadow: var(--el-box-shadow-light);
}
.context-menu-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 16px;
  font-size: var(--el-font-size-base);
  color: var(--el-text-color-primary);
  cursor: pointer;
  transition: background-color 0.15s;
  user-select: none;
}
.context-menu-item:hover {
  background-color: var(--el-fill-color-light);
}
.context-menu-item.danger {
  color: var(--el-color-danger);
}
.context-menu-item.danger:hover {
  background-color: var(--el-color-danger-light-9);
}
.context-menu-divider {
  height: 1px;
  margin: 4px 8px;
  background: var(--el-border-color-light);
}
```

- [ ] **步骤 3：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat(ImageModule): 右键菜单模板与样式"
```

---

### 任务 4：前端 — 右键菜单逻辑

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`

- [ ] **步骤 1：在 script setup 中追加状态和函数**

在 `script setup` 中追加：

```typescript
// ---- 右键菜单 ----
interface ContextMenuState {
  visible: boolean
  x: number
  y: number
  row: ImageItem | null
}

const contextMenu = reactive<ContextMenuState>({
  visible: false,
  x: 0,
  y: 0,
  row: null,
})

function showContextMenu(e: MouseEvent, row: ImageItem) {
  e.preventDefault()
  // 限制不超出视口
  const menuWidth = 160
  const menuHeight = 120
  let x = e.clientX
  let y = e.clientY
  if (x + menuWidth > window.innerWidth) x = window.innerWidth - menuWidth - 8
  if (y + menuHeight > window.innerHeight) y = window.innerHeight - menuHeight - 8

  contextMenu.x = x
  contextMenu.y = y
  contextMenu.row = row
  contextMenu.visible = true
}

function closeContextMenu() {
  contextMenu.visible = false
  contextMenu.row = null
}

async function ctxDownload() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()
  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.download_images([row.id])
      if (result.cancelled) return
      if (result.success) {
        ElMessage.success(`已下载 ${row.name}`)
      }
    } catch (e) {
      ElMessage.error('下载失败: ' + String(e))
    }
  }
}

async function ctxRename() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()

  const ext = row.name.replace(/.*\./, '')
  const baseName = row.name.replace(/\.[^.]+$/, '')

  try {
    const { value: newName } = await ElMessageBox.prompt(
      '输入新的文件名：',
      '重命名',
      {
        inputValue: row.name,
        inputPlaceholder: '请输入文件名',
        inputPattern: /\.(png|jpg|jpeg|bmp|gif|webp)$/i,
        inputErrorMessage: '扩展名不可修改',
        confirmButtonText: '确认',
        cancelButtonText: '取消',
        beforeClose: (action, instance, done) => {
          if (action === 'confirm') {
            const val = instance.inputValue
            if (!val) return
            // 检查扩展名是否被用户改了
            const newExt = val.replace(/.*\./, '')
            if (newExt !== ext) {
              instance.inputValue = baseName + '.' + ext
            }
          }
          done()
        },
      }
    )
    if (newName && newName !== row.name) {
      const api = window.pywebview?.api
      if (api) {
        const result = await api.rename_image(row.id, newName)
        if (result.success) {
          ElMessage.success('重命名成功')
          await refreshImageList()
        } else {
          ElMessage.error(result.reason || '重命名失败')
        }
      }
    }
  } catch {
    // 用户取消
  }
}

async function ctxDelete() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()

  try {
    await ElMessageBox.confirm(
      `确定删除「${row.name}」？此操作不可恢复。`,
      '确认删除',
      { confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return
  }

  const api = window.pywebview?.api
  if (api) {
    try {
      const result = await api.delete_images([row.id])
      const deletedSet = new Set(result.deleted)
      for (let i = images.length - 1; i >= 0; i--) {
        if (deletedSet.has(images[i].id)) {
          images.splice(i, 1)
        }
      }
      if (result.failed.length > 0) {
        ElMessage.warning(`删除失败: ${result.failed[0].reason}`)
      } else {
        ElMessage.success(`已删除 ${row.name}`)
      }
    } catch (e) {
      ElMessage.error('删除失败: ' + String(e))
    }
  }

  // 如果删除的是当前预览的图片，清除选中
  if (selectedImage.value && row.id === selectedImage.value.id) {
    selectedImage.value = null
  }
}

// 滚动时关闭右键菜单
function onTableScroll() {
  if (contextMenu.visible) closeContextMenu()
}
```

- [ ] **步骤 2：在 el-table 上绑定 contextmenu 和 scroll 事件**

给 el-table 添加 `@contextmenu` 和 `@scroll`：

找到 `<el-table ...>` 行，追加两个事件绑定。注意 el-table 的 `@contextmenu` 需要在 table 上监听而非行上（行没有 contextmenu 事件）。

```vue
<el-table ref="tableRef"
  :data="images"
  size="small"
  style="width: 100%"
  highlight-current-row
  @selection-change="onSelectionChange"
  @current-change="onRowChange"
  @row-contextmenu="showContextMenu"
  @scroll="onTableScroll"
  empty-text="暂无图片">
```

- [ ] **步骤 3：添加 `el-table` 的 ref 类型**

`onTableScroll` 需要获取 table 的 scroll 事件。el-table 不直接暴露 scroll 事件，需要通过 `tableRef` 的 body 元素监听。简化方案：在 `list-items-wrapper` 上监听 scroll（它才是滚动容器）：

```vue
<div class="list-items-wrapper"
  @dragover.prevent="onDragOver"
  @dragleave.prevent="onDragLeave"
  @drop.prevent="onDrop"
  @scroll="onTableScroll">
```

- [ ] **步骤 4：运行已有前端测试验证不破坏**

运行：`cd frontend && npx vitest run --reporter=verbose 2>&1`
预期：全部 PASS

- [ ] **步骤 5：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat(ImageModule): 右键菜单逻辑（下载/重命名/删除）"
```

---

### 自检检查清单

- [x] 规格覆盖：下载（任务 4）、重命名（任务 1+4）、删除（任务 4）全部覆盖
- [x] 无占位符：每个步骤包含完整代码
- [x] 类型一致性：`rename_image` 在 backend / _RootAPI / d.ts / frontend 中签名一致
- [x] 测试路径：`test_root_api.py` 从 `_RootAPI` 打进去，符合 CLAUDE.md 规则
