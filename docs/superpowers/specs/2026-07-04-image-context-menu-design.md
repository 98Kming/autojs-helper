# 图片列表右键菜单设计

## 概述

图片列表（ImageModule.vue `el-table`）当前仅有底部批量操作栏（勾选后批量下载/删除）。新增右键菜单，支持对单张图片的快捷操作：下载、重命名、删除。

## 设计要求

- 右键菜单为单项操作，作用在右键点击的行上
- 使用自定义 div 实现右键菜单，不引入第三方库
- 菜单风格与 Element Plus 主题一致

## 交互设计

### 右键菜单触发

- `el-table` 行上监听 `@contextmenu.prevent` 阻止浏览器默认菜单
- 记录当前行数据（`row`）和鼠标坐标（`x, y`）
- 用 `teleport to="body"` 渲染菜单 div，避免被父容器 overflow 裁剪

### 菜单定位与关闭

- 菜单位置：以鼠标点击坐标为左上角
- 菜单超出视口时通过 CSS/JS 微调（不超出右边界和下边界）
- 关闭条件：
  - 点击菜单外部（document click 监听）
  - 滚动表格
  - 执行完任一操作后

### 菜单项布局

```
下载
重命名
───────
删除（红色、danger 样式）
```

删除操作带分隔线且标红，强调不可逆性。

## 功能规格

### 下载

- 调用 `api.download_images([row.id])`
- 复用后端 `ImageAPI.download_images` 批量下载 API（传单 ID 数组即可）
- 无确认弹窗，直接弹出系统目录选择对话框

### 重命名

**前端交互：**
- 点击"重命名" → 弹出 `ElMessageBox.prompt`
- 预填当前文件名（`row.name`）
- 用户只允许修改文件名称部分，扩展名锁定不可改
- 输入框下方提示："扩展名不可修改"

**后端新增 API：**
```python
def rename_image(self, old_name: str, new_name: str) -> dict:
```

逻辑：
1. 校验 `old_name` 文件存在
2. 校验 `new_name` 不含 `..`/ `/` / `\`
3. 校验 `os.path.splitext(new_name)[1] == os.path.splitext(old_name)[1]`（扩展名一致）
4. 校验 `new_name` 不与现有文件冲突（同名返回错误，由前端提示用户换名）
5. `os.rename(old_path, new_path)`
6. 返回 `{"success": True, "old_name": ..., "new_name": ...}`

**`_RootAPI` 转发 + `pywebview.d.ts` 类型声明同步更新。**

### 删除

- 弹出 `ElMessageBox.confirm`：`确定删除「{row.name}」？此操作不可恢复。`
- 确认后调用 `api.delete_images([row.id])`
- 从 `images` 数组移除已删文件
- 如果当前预览的图片正是被删文件，清除选中状态

## 数据流

```
右键行 → @contextmenu → 记录 { row, x, y } → 显示菜单
  ├─ 点击"下载"  → api.download_images([id]) → 系统目录选择 → 完成 → 关闭菜单
  ├─ 点击"重命名" → ElMessageBox.prompt → api.rename_image(id, newName) → 刷新列表 → 关闭菜单
  └─ 点击"删除"  → ElMessageBox.confirm → api.delete_images([id]) → 移除列表项 → 关闭菜单
```

## 后端变更

### ImageAPI.rename_image

方法签名与逻辑如上所述。错误返回：
- `{"success": False, "reason": "文件不存在"}`
- `{"success": False, "reason": "扩展名不匹配"}`
- `{"success": False, "reason": "目标文件名已存在"}`
- `{"success": False, "reason": "非法文件名"}`

### _RootAPI 转发

```python
def rename_image(self, old_name: str, new_name: str) -> dict:
    return self._image.rename_image(old_name, new_name)
```

## 前端变更

### ImageModule.vue

| 位置 | 内容 |
|------|------|
| template | 新增 `<teleport to="body">` 内的右键菜单 div |
| style | 新增 `.context-menu` / `.context-menu-item` / `.context-menu-divider` 样式 |
| script setup | 新增 `contextMenu` 响应式状态 + 操作函数 |

### pywebview.d.ts

新增：
```typescript
rename_image: (old_name: string, new_name: string) => Promise<{
  success: boolean; old_name?: string; new_name?: string; reason?: string
}>
```

## 测试

- 右键菜单是否在正确位置显示
- 点击菜单外关闭
- 滚动关闭
- 下载/删除/重命名各操作的功能正确性（后端测试通过 `test_image_api.py`）

## 未实现（YAGNI）

- 拖拽排序
- 批量右键操作
- 复制图片到剪贴板
- 图片信息预览（右键查看属性）
