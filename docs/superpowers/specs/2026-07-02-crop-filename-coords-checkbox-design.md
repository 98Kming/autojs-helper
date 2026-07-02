# 裁剪文件名拼接坐标复选框 设计规格

## 概述

裁剪功能的文件名默认附加坐标信息（如 `_10_20_110_100.png`），提供复选框让用户控制是否在保存时拼接坐标。

## 需求

- 文件名输入框默认显示 `{原图名}_crop.png`（不再实时填入坐标）
- 用户可手动编辑文件名输入框
- 新增复选框"文件名拼接坐标"，默认勾选
- 勾选 → 点击执行时保存为 `{文件名输入框的值}_x1_y1_x2_y2.png`
- 不勾选 → 点击执行时保存为 `{文件名输入框的值}`

## 修改清单

### 1. 数据模型 — ImageModule.vue

```typescript
params: reactive({
  crop: { x: 0, y: 0, width: 100, height: 100, filename: '', appendCoords: true },
})
```

### 2. 模板 — 裁剪参数区新增复选框

在 4 个坐标输入框下方、文件名输入框上方插入：

```html
<div class="param-row" style="justify-content: flex-start; padding: 4px 0;">
  <el-checkbox v-model="params.crop.appendCoords" size="small">
    文件名拼接坐标
  </el-checkbox>
</div>
```

### 3. updateSuggestedFilename() — 改为生成 `{原图名}_crop.png`

不再生成坐标格式的文件名：

```typescript
function updateSuggestedFilename() {
  if (filenameCustomized.value) return
  const fn = activeFn.value
  if (fn === 'crop') {
    const base = selectedImage.value?.filename?.replace(/\.[^.]+$/, '') ?? 'crop'
    params.crop.filename = `${base}_crop.png`
  } else if (fn === 'grayscale' && selectedImage.value) {
    // ... 保持不变
  }
  // ... 其他功能不变
}
```

### 4. executeCrop() — 执行时根据复选框拼接坐标

```typescript
async function executeCrop() {
  const imgId = getCurrentImageId()
  if (!imgId) { ElMessage.warning('请先选择一张图片'); return }
  const p = params.crop
  if (p.width <= 0 || p.height <= 0) { ElMessage.warning('请设置有效的裁剪区域'); return }

  let saveFilename = p.filename
  if (p.appendCoords && p.width > 0 && p.height > 0) {
    const x2 = p.x + p.width
    const y2 = p.y + p.height
    const base = p.filename.replace(/\.[^.]+$/, '')
    saveFilename = `${base}_${p.x}_${p.y}_${x2}_${y2}.png`
  }

  const result = await api.crop_image(imgId, p.x, p.y, p.width, p.height, saveFilename)
  // ... 后续处理不变
}
```

### 5. watch 调整 — 切换图片时触发 crop 文件名更新

当前 `watch(selectedImage)` 跳过了 crop 功能（因之前坐标是实时预览），现需放开，让 crop 也能更新原图名：

```typescript
watch(selectedImage, () => {
  if (!filenameCustomized.value && activeFn.value !== 'screenshot') {
    updateSuggestedFilename()
  }
})
```

复选框切换时**不**需要额外 watch——`appendCoords` 只影响执行时的拼接逻辑，不影响文件名输入框内容。

### 6. 后端 — 无需改动

## 边界情况

- **用户手动编辑文件名**：`filenameCustomized = true`，`updateSuggestedFilename` 不覆盖，执行时以输入框当前值作为拼接基础
- **切换复选框**：仅改变 `appendCoords` 标记，不影响文件名输入框内容
- **未框选区域**：宽高为 0 时不拼接坐标，直接保存为文件名输入框的值

## 不变更的部分

- 后端 crop_image 接口签名和实现
- 其他图像功能的文件名行为
- 裁剪交互（拖拽、画布叠加）
