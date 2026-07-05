# 重命名输入框去掉后缀 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 图片重命名时输入框只展示文件主干名，不展示后缀

**架构：** 纯前端改动，修改 `ImageModule.vue` 的 `ctxRename()` 函数，将 `inputValue` 由 `row.name` 改为去后缀的主干名，去掉扩展名校验逻辑，提交前自动拼接后缀

**技术栈：** Vue 3 + Element Plus + TypeScript

---

### 文件结构

| 文件 | 职责 | 改动 |
|------|------|------|
| `frontend/src/components/ImageModule.vue:1352-1398` | `ctxRename()` 重命名入口 | 修改 |

---

### 任务 1：修改 ctxRename()

**文件：** 修改 `frontend/src/components/ImageModule.vue:1352-1398`

- [ ] **步骤 1：修改 `ctxRename()`**

将这段代码（1352-1398 行）：

```typescript
async function ctxRename() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()

  const ext = row.name.replace(/.*\./, '')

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
        beforeClose: (action: string, instance: any, done: Function) => {
          if (action === 'confirm') {
            const val = instance.inputValue
            if (!val) return
            const newExt = val.replace(/.*\./, '')
            if (newExt !== ext) {
              ElMessage.warning('扩展名不可修改')
              return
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
```

改为：

```typescript
async function ctxRename() {
  const row = contextMenu.row
  if (!row) return
  closeContextMenu()

  const ext = row.name.replace(/.*\./, '')
  const stem = row.name.replace(/\.\w+$/, '')

  try {
    const { value: newStem } = await ElMessageBox.prompt(
      '输入新的文件名：',
      '重命名',
      {
        inputValue: stem,
        inputPlaceholder: `文件名（无需输入 .${ext}）`,
        confirmButtonText: '确认',
        cancelButtonText: '取消',
      }
    )
    const newName = newStem + '.' + ext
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
```

改动说明：
1. `inputValue: row.name` → `inputValue: stem`（只填主干）
2. 去掉 `inputPattern` / `inputErrorMessage` / `beforeClose` 整个校验块
3. `inputPlaceholder` 提示不用输入后缀
4. 新增 `const newName = newStem + '.' + ext` 拼接后缀
5. 变量名 `newName` → `newStem` 反映内容变化
6. `if (newName && newName !== row.name)` 保持不变

- [ ] **步骤 2：验证改动**

**方式：** 手动验证

1. 构建/启动前端（如使用 `npm run dev`）
2. 在图片列表中右键 → 重命名
3. 确认输入框只显示文件名主干（如 "screenshot" 而非 "screenshot.png"）
4. 输入新文件名，确认 → 重命名成功
5. 重命名后列表刷新，文件名正确（含后缀）

- [ ] **步骤 3：Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "fix: 重命名输入框去掉后缀，用户只编辑主干名"
```
