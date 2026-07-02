# 裁剪文件名拼接坐标复选框 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** 在裁剪参数区新增复选框，控制文件名是否拼接坐标

**架构：** 纯前端改动——`ImageModule.vue` 新增 `params.crop.appendCoords` 状态、模板中插入复选框、修改 `updateSuggestedFilename()` 生成 `{原图名}_crop.png`、修改 `executeCrop()` 执行时按需拼接坐标

**技术栈：** Vue 3, Element Plus, TypeScript

---

### 任务 1: params 初始化 + 模板复选框

**文件：**
- 修改：`frontend/src/components/ImageModule.vue:L330`（params 初始化）
- 修改：`frontend/src/components/ImageModule.vue:L132-153`（裁剪模板区域）

- [ ] **步骤 1: params.crop 新增 appendCoords 字段**

将：
```typescript
crop: { x: 0, y: 0, width: 100, height: 100, filename: '' },
```
改为：
```typescript
crop: { x: 0, y: 0, width: 100, height: 100, filename: '', appendCoords: true },
```

- [ ] **步骤 2: 裁剪参数区插入复选框**

坐标输入框（X, Y, 宽度, 高度）闭合后、`</template>` 前插入：

```html
<div class="param-row" style="justify-content: flex-start; padding: 4px 0;">
  <el-checkbox v-model="params.crop.appendCoords" size="small">
    文件名拼接坐标
  </el-checkbox>
</div>
```

- [ ] **步骤 3: Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 裁剪功能新增 appendCoords 状态和复选框"
```

---

### 任务 2: updateSuggestedFilename 改为生成 `{原图名}_crop.png`

**文件：**
- 修改：`frontend/src/components/ImageModule.vue:L365-375`

- [ ] **步骤 1: 修改 updateSuggestedFilename 的 crop 分支**

将：
```typescript
if (fn === 'crop') {
  const p = params.crop
  const x2 = p.x + p.width
  const y2 = p.y + p.height
  if (p.width > 0 && p.height > 0) {
    params.crop.filename = `_${p.x}_${p.y}_${x2}_${y2}.png`
  }
}
```
改为：
```typescript
if (fn === 'crop') {
  if (params.crop.width > 0 && params.crop.height > 0) {
    const base = selectedImage.value?.filename?.replace(/\.[^.]+$/, '') ?? 'crop'
    params.crop.filename = `${base}_crop.png`
  }
}
```

- [ ] **步骤 2: Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 裁剪文件名默认改为原图名_crop.png"
```

---

### 任务 3: executeCrop 执行时按复选框拼接坐标

**文件：**
- 修改：`frontend/src/components/ImageModule.vue:L959-977`

- [ ] **步骤 1: 修改 executeCrop**

将：
```typescript
async function executeCrop() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.crop
  if (p.width <= 0 || p.height <= 0) { ElMessage.warning('请设置有效的裁剪区域'); return }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    const fn = p.filename || undefined
    const result = await api.crop_image(imgId, p.x, p.y, p.width, p.height, fn)
    if (result.success) {
      ElMessage.success('裁剪成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '裁剪失败')
    }
  } catch (e) { ElMessage.error('裁剪失败: ' + String(e)) }
}
```
改为：
```typescript
async function executeCrop() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.crop
  if (p.width <= 0 || p.height <= 0) { ElMessage.warning('请设置有效的裁剪区域'); return }
  const api = window.pywebview?.api
  if (!api) { ElMessage.info('此功能需要 pywebview 环境'); return }
  try {
    let saveFilename = p.filename || undefined
    if (p.appendCoords && p.filename) {
      const x2 = p.x + p.width
      const y2 = p.y + p.height
      const base = p.filename.replace(/\.[^.]+$/, '')
      saveFilename = `${base}_${p.x}_${p.y}_${x2}_${y2}.png`
    }
    const result = await api.crop_image(imgId, p.x, p.y, p.width, p.height, saveFilename)
    if (result.success) {
      ElMessage.success('裁剪成功')
      await refreshImageList()
      if (images.length > 0) selectedId.value = images[0].id
    } else {
      ElMessage.error(result.reason || '裁剪失败')
    }
  } catch (e) { ElMessage.error('裁剪失败: ' + String(e)) }
}
```

- [ ] **步骤 2: Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "feat: 裁剪执行时按 appendCoords 决定是否拼接坐标"
```

---

### 任务 4: watch(selectedImage) 放开 crop 限制

**文件：**
- 修改：`frontend/src/components/ImageModule.vue:L732-737`

- [ ] **步骤 1: watch 条件中移除 crop 排除**

将：
```typescript
watch(selectedImage, () => {
  if (!filenameCustomized.value && activeFn.value !== 'screenshot' && activeFn.value !== 'crop') {
    updateSuggestedFilename()
  }
})
```
改为：
```typescript
watch(selectedImage, () => {
  if (!filenameCustomized.value && activeFn.value !== 'screenshot') {
    updateSuggestedFilename()
  }
})
```

- [ ] **步骤 2: Commit**

```bash
git add frontend/src/components/ImageModule.vue
git commit -m "fix: 切换图片时同步更新裁剪文件名（原图名）"
```
