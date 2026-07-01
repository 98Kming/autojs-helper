# 图像功能按钮参数 UI 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。

**目标：** ImageModule 的参数区根据选中的功能按钮动态渲染对应的参数控件（仅 UI，无后端调用）。

**架构：** 只改一个文件 `frontend/src/components/ImageModule.vue`。params 对象从扁平结构重构为按功能分组的结构，模板中用 v-if 切换参数控件组。执行按钮保持无 handler。

**技术栈：** Vue 3 + Element Plus + TypeScript

---

## 涉及文件

| 文件 | 改动类型 |
|------|---------|
| `frontend/src/components/ImageModule.vue` | 修改 |

---

### 任务 1：重构 params 数据对象

将原来的扁平 params 替换为按功能分组的结构。

```ts
const params = reactive({
  crop: { x: 0, y: 0, width: 100, height: 100, filename: '' },
  grayscale: { filename: '' },
  threshold: { type: 'binary', threshold_value: 128, max_value: 255, filename: '' },
  binary: { adaptive_method: 'mean_c', threshold_type: 'binary', max_value: 255, block_size: 11, c_constant: 2, filename: '' },
  recognize: {
    threshold: 0.9,
    regionEnabled: false, region_x: 0, region_y: 0, region_w: 100, region_h: 100,
    filename: ''
  },
})
```

同时添加 `currentFilename` 和 `currentFilenamePlaceholder` 两个计算属性，用于 exec-area 的文件名输入框按当前功能切换绑定。

```ts
const currentFilename = computed({
  get: () => {
    if (activeFn.value === 'screenshot') return ''
    const p = (params as any)[activeFn.value]
    return p?.filename ?? ''
  },
  set: (val: string) => {
    if (activeFn.value === 'screenshot') return
    const p = (params as any)[activeFn.value]
    if (p) p.filename = val
  },
})

const currentFilenamePlaceholder = computed(() => {
  const map: Record<string, string> = {
    screenshot: 'screenshot_01',
    crop: 'crop_01',
    grayscale: 'grayscale_01',
    threshold: 'threshold_01',
    binary: 'binary_01',
    recognize: 'match_01',
  }
  return map[activeFn.value] ?? ''
})
```

### 任务 2：参数区模板——按功能动态渲染

将参数区（`.params-area` 和 `.exec-area`）的硬编码内容替换为动态渲染。

```html
<div class="params-area">
  <!-- 截图：无参数 -->
  <template v-if="activeFn === 'screenshot'">
    <div class="param-group">
      <label class="param-label">点击「执行」直接全屏截图</label>
    </div>
  </template>

  <!-- 裁剪 -->
  <template v-if="activeFn === 'crop'">
    <div class="param-row">
      <div class="param-group half">
        <label class="param-label">X</label>
        <el-input-number v-model="params.crop.x" size="small" :min="0" controls-position="right" />
      </div>
      <div class="param-group half">
        <label class="param-label">Y</label>
        <el-input-number v-model="params.crop.y" size="small" :min="0" controls-position="right" />
      </div>
    </div>
    <div class="param-row">
      <div class="param-group half">
        <label class="param-label">宽度</label>
        <el-input-number v-model="params.crop.width" size="small" :min="1" controls-position="right" />
      </div>
      <div class="param-group half">
        <label class="param-label">高度</label>
        <el-input-number v-model="params.crop.height" size="small" :min="1" controls-position="right" />
      </div>
    </div>
  </template>

  <!-- 灰度化 -->
  <template v-if="activeFn === 'grayscale'">
    <div class="param-group">
      <label class="param-label">点击「执行」直接灰度化当前图片</label>
    </div>
  </template>

  <!-- 阈值化 -->
  <template v-if="activeFn === 'threshold'">
    <div class="param-group">
      <label class="param-label">类型</label>
      <el-select v-model="params.threshold.type" size="small">
        <el-option label="Binary" value="binary" />
        <el-option label="Binary Inv" value="binary_inv" />
        <el-option label="Trunc" value="trunc" />
        <el-option label="ToZero" value="tozero" />
        <el-option label="ToZero Inv" value="tozero_inv" />
        <el-option label="Otsu" value="otsu" />
        <el-option label="Triangle" value="triangle" />
      </el-select>
    </div>
    <div class="param-group">
      <label class="param-label">阈值 {{ params.threshold.threshold_value }}</label>
      <el-slider v-model="params.threshold.threshold_value" :min="0" :max="255" size="small" />
    </div>
    <div class="param-group">
      <label class="param-label">最大值 {{ params.threshold.max_value }}</label>
      <el-slider v-model="params.threshold.max_value" :min="0" :max="255" size="small" />
    </div>
  </template>

  <!-- 二值化 -->
  <template v-if="activeFn === 'binary'">
    <div class="param-group">
      <label class="param-label">自适应方法</label>
      <el-select v-model="params.binary.adaptive_method" size="small">
        <el-option label="均值 (MEAN_C)" value="mean_c" />
        <el-option label="高斯 (GAUSSIAN_C)" value="gaussian_c" />
      </el-select>
    </div>
    <div class="param-group">
      <label class="param-label">阈值类型</label>
      <el-select v-model="params.binary.threshold_type" size="small">
        <el-option label="Binary" value="binary" />
        <el-option label="Binary Inv" value="binary_inv" />
      </el-select>
    </div>
    <div class="param-group">
      <label class="param-label">最大值 {{ params.binary.max_value }}</label>
      <el-slider v-model="params.binary.max_value" :min="0" :max="255" size="small" />
    </div>
    <div class="param-row">
      <div class="param-group half">
        <label class="param-label">块大小</label>
        <el-input-number v-model="params.binary.block_size" size="small" :min="3" :step="2" controls-position="right" />
      </div>
      <div class="param-group half">
        <label class="param-label">C 常数</label>
        <el-input-number v-model="params.binary.c_constant" size="small" controls-position="right" />
      </div>
    </div>
  </template>

  <!-- 识图 -->
  <template v-if="activeFn === 'recognize'">
    <div class="param-group">
      <label class="param-label">相似度 {{ params.recognize.threshold.toFixed(2) }}</label>
      <el-slider v-model="params.recognize.threshold" :min="0" :max="1" :step="0.05" size="small" />
    </div>
    <div class="param-group">
      <el-collapse accordion>
        <el-collapse-item title="限定搜索区域">
          <div class="param-row">
            <div class="param-group half">
              <label class="param-label">X</label>
              <el-input-number v-model="params.recognize.region_x" size="small" :min="0" controls-position="right" />
            </div>
            <div class="param-group half">
              <label class="param-label">Y</label>
              <el-input-number v-model="params.recognize.region_y" size="small" :min="0" controls-position="right" />
            </div>
          </div>
          <div class="param-row">
            <div class="param-group half">
              <label class="param-label">宽度</label>
              <el-input-number v-model="params.recognize.region_w" size="small" :min="1" controls-position="right" />
            </div>
            <div class="param-group half">
              <label class="param-label">高度</label>
              <el-input-number v-model="params.recognize.region_h" size="small" :min="1" controls-position="right" />
            </div>
          </div>
        </el-collapse-item>
      </el-collapse>
    </div>
  </template>
</div>

<div class="exec-area">
  <div class="param-group">
    <label class="param-label">文件名</label>
    <el-input v-model="currentFilename" size="small" :placeholder="currentFilenamePlaceholder" />
  </div>
  <el-button type="primary" size="small" class="exec-btn">▶ 执行</el-button>
</div>
```

### 任务 3：CSS 样式

```css
/* 参数行（双列布局） */
.param-row {
  display: flex; gap: 8px;
}
.param-group.half {
  flex: 1;
}
.param-group .el-select,
.param-group .el-input-number { width: 100%; }

/* 参数区 */
.params-area { flex: 1; padding: 10px; overflow: hidden; }
```

### 任务 4：验证

```bash
cd frontend && npx vue-tsc --noEmit 2>&1 | head -30
npx vite build 2>&1 | tail -10
```

手动检查各功能切换时参数区是否正确渲染。
